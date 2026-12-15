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

from autosxchange_mcp import search
from safe_image_redirect import fetch_image, ImageFetchError

spec = importlib.util.spec_from_file_location("catalog", Path(__file__).with_name("catalog-evaluation.py"))
catalog = importlib.util.module_from_spec(spec)
spec.loader.exec_module(catalog)

MAX_IMAGE_CHECKS = 30  # Per market; deferred URLs are reported, never counted as verified.
# Preserve provider-returned image URLs verbatim, including common CDN
# cache parameters and the provider-supplied signature. Never mint signatures,
# strip access controls or log URL query values. Redirects are validated.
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
    def check_query(candidate):
        keys = {key for key, _ in parse_qsl(urlsplit(candidate).query, keep_blank_values=True)} - ALLOWED_QUERY_KEYS
        if keys:
            raise ImageFetchError("unreviewed_redirect_query")
    try:
        from PIL import Image
        body, hops = fetch_image(url, blocked, check_query)
        with Image.open(io.BytesIO(body)) as image:
            size_ok = image.width >= 200 and image.height >= 150
            if image.width * image.height > 30000000:
                return False, "pixel_limit", set()
            image.verify()
        with Image.open(io.BytesIO(body)) as decoded:
            decoded.load()
        return size_ok, None if size_ok else "undersized", set()
    except ImageFetchError as error:
        if error.host:
            print(json.dumps({"redirectHostForReview":error.host,"sourceHost":urlsplit(url).hostname}), flush=True)
        return False, error.category, set()
    except (OSError, ValueError, TimeoutError, URLError) as error:
        return False, type(error).__name__, set()



def audit(result, market, requested=10, verifier=verify_image):
    rows = rows_by_vin(result)
    errors, unreviewed_keys, blocked = Counter(), Counter(), set()
    field_gaps = Counter()
    photo_gaps = Counter()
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
        def valid_field(r, field):
            value = r.get(field)
            if field == "price":
                return type(value) in (int, float) and value > 0
            return bool(value)
        required = ("year", "make", "model", "price", "seller", "listingUrl")
        for field in required:
            if not any(valid_field(r, field) for r in records):
                field_gaps[field] += 1
        if not urls: photo_gaps["missing_url"] += 1
        elif not good: photo_gaps["no_decoded_image"] += 1
        complete_listing = any(all(valid_field(r, field) for field in required) for r in records)
        usable += bool(good and complete_listing)
    return {
        "market": market, "requested": requested, "validUniqueVins": len(rows),
        "vehiclesWithPhotoUrls": with_urls, "returnedPhotoUrlAssociations": associations,
        "photoUrlsEvaluated": evaluated, "photoUrlsDecoded": decoded, "photoUrlsDeferred": deferred,
        "vehiclesWithDecodedImages": with_decoded,
        "vehiclesWithAllReturnedPhotosDecoded": all_returned_decoded,
        "inventoryAndDecodedImage": usable, "technicalYieldPercent": 100 * usable / requested,
        "unreviewedQueryKeys": dict(unreviewed_keys), "imageErrors": dict(errors),
        "missingRequiredFields": dict(field_gaps), "photoGaps": dict(photo_gaps),
        "sourceGalleryCompletenessVerified": False, "allSourcePhotosVerified": None,
        "visualVehicleMatchVerified": False, "fullAcceptancePercent": None,
        "productionDisplayEnabled": False,
    }


if __name__ == "__main__":
    market, zip_code, make, model = sys.argv[1:5]
    print(json.dumps(audit(search(make, model, zip_code, 10), market)), flush=True)
