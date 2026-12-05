"""Read-only inventory URL quality audit. Never modifies existing records."""
import csv
import glob
import json
import re
from collections import Counter
from pathlib import Path
from urllib.parse import unquote, urlsplit, parse_qsl

DETAIL = re.compile(r"(?:^|/)(?:vdp|vin|vehicle-details?|vehicle-detail|vehicle-information)(?:/|$)|(?:^|[-_/])(?:19|20)\d{2}[-_/][a-z0-9]+[-_/][a-z0-9]+", re.I)
VIN = re.compile(r"(?<![a-z0-9])[a-hj-npr-z0-9]{17}(?![a-z0-9])", re.I)
CONTENT = re.compile(r"(?:^|[/_-])(?:blogs?|articles?|news|inspection|inspections|car-care|reviews?|research|maintenance|service|parts|coupon|finance)(?:[/_.-]|$)", re.I)
FIELDS = ("New Inventory URL", "Used Inventory URL")

def reason(url):
    if not url:
        return ""
    try:
        parsed = urlsplit(url)
        path = unquote(parsed.path).lower()
        if DETAIL.search(path) or any(any(c.isdigit() for c in m.group()) for m in VIN.finditer(path)) or any(k.lower() in ("vin", "stocknumber", "stock_number", "vehicleid", "vehicle_id") and v for k,v in parse_qsl(parsed.query)):
            return "suspect_vehicle_detail"
        if CONTENT.search(path):
            return "suspect_non_inventory_page"
    except ValueError:
        return "suspect_invalid_url"
    return ""

def read(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        yield from csv.DictReader(f)

def audit(root=Path(".")):
    output = []
    seen = set()
    for filename in sorted((root / "data").glob("dealers-*.csv")) + [root / "results" / "discoveries.csv"]:
        if not filename.exists():
            continue
        origin = "source_snapshot" if filename.parent.name == "data" else "production_discoveries"
        for record in read(filename):
            row = record.get("Sheet Row", "")
            for field in FIELDS:
                url = (record.get(field) or "").strip()
                key = (origin, row, field, url)
                if not url or key in seen:
                    continue
                seen.add(key)
                issue = reason(url)
                if issue:
                    output.append({"origin": origin, "sheet_row": row, "field": field, "reason": issue, "url": url})
    return output

def main():
    suspects = audit()
    out = Path("inventory-quality")
    out.mkdir(exist_ok=True)
    with (out / "suspects.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["origin", "sheet_row", "field", "reason", "url"])
        writer.writeheader()
        writer.writerows(suspects)
    summary = {"read_only": True, "review_required": True, "suspects_total": len(suspects), "by_reason": dict(Counter(x["reason"] for x in suspects)), "by_origin": dict(Counter(x["origin"] for x in suspects)), "notes": "Suspects are not confirmed errors. No production records modified."}
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))

if __name__ == "__main__":
    main()
