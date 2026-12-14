"""Bounded, targeted AutosXchange photo audit. Never claims complete source galleries."""
import importlib.util
import io
import ipaddress
import json
import socket
import sys
from collections import Counter
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qsl, urlsplit
from urllib.request import Request, build_opener

from autosxchange_mcp import NoRedirect, search

spec = importlib.util.spec_from_file_location("catalog", Path(__file__).with_name("catalog-evaluation.py"))
catalog = importlib.util.module_from_spec(spec)
spec.loader.exec_module(catalog)

MAX_IMAGE_CHECKS = 30  # Per market; deferred URLs are reported, never counted as verified.
# Preserve provider-returned image URLs verbatim, including common CDN
# cache parameters and the provider-supplied signature. Never mint signatures,
# strip access controls, follow redirects, or log URL query values.
ALLOWED_QUERY_KEYS = frozenset({"impolicy", "w", "h", "width", "height", "quality", "format", "resize", "a", "cb", "_", "sig"})


def rows_by_vin(result):
    rows = {}

    def walk(value):
        if isinstance(value, dict):
            if catalog.valid(value.get("vin")):
                rows.setdefault(value["vin"], []).append(value)
            for item in value.values():
                walk(item)
        elif isinstance(value, list):
            for item in value:
                walk(item)

    walk(result.get("structuredContent", {}))
    for item in result.get("content", []):
        if item.get("type") == "text":
            try:
                walk(json.loads(item["text"]))
            except (ValueError, KeyError):
                pass
    return rows


def returned_photo_urls(records):
    urls = set()
    for row in records:
        media = row.get("media") if isinstance(row.get("media"), dict) else {}
        urls.update(catalog.photo_urls(*(row.get(key) for key in ("image", "images", "photos", "gallery")), media))
    return sorted(urls)


def verify_image(url, blocked):
    """Return decoded image status, error category, and unreviewed query key names."""
    try:
        parts = urlsplit(url)
        invalid = (parts.scheme != "https" or parts.username or parts.password or parts.hostname in blocked or parts.fragment or parts.port or not parts.hostname or len(url) > 4096)
    except ValueError:
        return False, "skipped_url", set()
    if invalid:
        return False, "skipped_url", set()
    unknown = {key for key, _ in parse_qsl(parts.query, keep_blank_values=True)} - ALLOWED_QUERY_KEYS
    if unknown:
        return False, "unreviewed_query", unknown
    try:
        if not all(ipaddress.ip_address(addr[4][0]).is_global for addr in socket.getaddrinfo(parts.hostname, 443)):
            return False, "nonpublic_dns", set()
        from PIL import Image
        with build_opener(NoRedirect()).open(Request(url, headers={"Accept": "image/*", "User-Agent": "AutoPilotInventoryEvaluation/0.1"}), timeout=12) as response:
            body = response.read(8000001)
            if len(body) > 8000000 or not response.headers.get("Content-Type", "").startswith("image/"):
                return False, "invalid_image_response", set()
            with Image.open(io.BytesIO(body)) as image:
                size_ok = image.width >= 200 and image.height >= 150
                if image.width * image.height > 30000000:
                    return False, "pixel_limit", set()
                image.verify()
            # verify() checks integrity; load() separately decodes pixel data.
            with Image.open(io.BytesIO(body)) as decoded:
                decoded.load()
            return size_ok, None if size_ok else "undersized", set()
    except HTTPError as error:
        if error.code in (401, 403, 429):
            blocked.add(parts.hostname)
        return False, str(error.code), set()
    except (OSError, ValueError, TimeoutError, URLError) as error:
        return False, type(error).__name__, set()


def audit(result, market, requested=10, verifier=verify_image):
    rows = rows_by_vin(result)
    errors, unreviewed_keys, blocked = Counter(), Counter(), set()
    with_urls = with_decoded = all_returned_decoded = usable = associations = evaluated = decoded = deferred = 0
    for records in rows.values():
        urls = returned_photo_urls(records)
        associations += len(urls)
        with_urls += bool(urls)
        good = 0
        for url in urls:
            if evaluated >= MAX_IMAGE_CHECKS:
                deferred += 1
                continue
            evaluated += 1
            ok, error, keys = verifier(url, blocked)
            good += bool(ok)
            decoded += bool(ok)
            if error:
                errors[error] += 1
            unreviewed_keys.update(keys)
        with_decoded += bool(good)
        all_returned_decoded += bool(urls and good == len(urls))
        complete_listing = any(r.get("year") and r.get("make") and r.get("model") and isinstance(r.get("price"), (int, float)) and r["price"] > 0 and r.get("seller") and r.get("listingUrl") for r in records)
        usable += bool(good and complete_listing)
    return {
        "market": market, "requested": requested, "validUniqueVins": len(rows),
        "vehiclesWithPhotoUrls": with_urls, "returnedPhotoUrlAssociations": associations,
        "photoUrlsEvaluated": evaluated, "photoUrlsDecoded": decoded, "photoUrlsDeferred": deferred,
        "vehiclesWithDecodedImages": with_decoded,
        "vehiclesWithAllReturnedPhotosDecoded": all_returned_decoded,
        "inventoryAndDecodedImage": usable, "technicalYieldPercent": 100 * usable / requested,
        "unreviewedQueryKeys": dict(unreviewed_keys), "imageErrors": dict(errors),
        "sourceGalleryCompletenessVerified": False, "allSourcePhotosVerified": None,
        "visualVehicleMatchVerified": False, "fullAcceptancePercent": None,
        "productionDisplayEnabled": False,
    }


if __name__ == "__main__":
    market, zip_code, make, model = sys.argv[1:5]
    print(json.dumps(audit(search(make, model, zip_code, 10), market)), flush=True)
