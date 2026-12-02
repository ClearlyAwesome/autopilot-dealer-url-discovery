"""Read-only production integrity audit."""
import csv
import glob
import json
from pathlib import Path

def read(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        yield from csv.DictReader(f)

def main():
    ids=set()
    errors=[]
    counts={}
    for path in sorted(glob.glob("data/dealers-*.csv")):
        for row in read(path):
            key=row.get("Sheet Row","")
            if not key.isdigit() or key in ids:
                errors.append(f"{path}: invalid or duplicate row {key}")
            ids.add(key)
    if not ids:
        errors.append("Empty directory")
    for name in ("audit","discoveries","contacts"):
        seen=set()
        count=0
        for row in read(f"results/{name}.csv"):
            key=row.get("Sheet Row","")
            count+=1
            if key not in ids:
                errors.append(f"{name}: orphan row {key}")
            if name!="audit" and key in seen:
                errors.append(f"{name}: duplicate row {key}")
            seen.add(key)
        counts[name]=count
    report={"directory_ids":len(ids),"result_counts":counts,"errors":errors}
    print(json.dumps(report,indent=2))
    if errors:
        raise SystemExit(1)

if __name__=="__main__":
    main()
