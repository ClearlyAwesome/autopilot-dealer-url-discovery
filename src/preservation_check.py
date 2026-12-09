"""Compare working results with a Git baseline without modifying records."""
import csv
import io
import subprocess
from collections import Counter
from pathlib import Path

def baseline(path):
    raw = subprocess.check_output(["git", "show", f"HEAD:{path}"])
    return list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))

def current(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))

def main():
    path = "results/audit.csv"
    before = Counter(tuple(sorted(r.items())) for r in baseline(path))
    after = Counter(tuple(sorted(r.items())) for r in current(path))
    if before - after:
        raise RuntimeError("Historical audit records changed or disappeared")
    for name, fields in (
        ("discoveries", ("New Inventory URL", "Used Inventory URL", "Lease Specials URL")),
        ("contacts", ("Email", "Contact Form URL")),
    ):
        path = f"results/{name}.csv"
        old = baseline(path)
        new = {r["Sheet Row"]: r for r in current(path)}
        for row in old:
            key = row["Sheet Row"]
            if key not in new:
                raise RuntimeError(f"Missing {name} record {key}")
            for field in fields:
                if row.get(field) and row[field] != new[key].get(field):
                    raise RuntimeError(f"Changed existing {name} value: {key} {field}")
    # Phone observations and attempts must remain strictly append-only.
    for filename in ("results/phones.csv", "results/phone_audit.csv"):
        exists_at_head = subprocess.run(["git", "cat-file", "-e", f"HEAD:{filename}"],
                                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0
        if exists_at_head:
            before = Counter(tuple(sorted(r.items())) for r in baseline(filename))
            after = Counter(tuple(sorted(r.items())) for r in current(filename))
            if before - after:
                raise RuntimeError(f"Historical phone rows changed or disappeared: {filename}")
    subprocess.run(["git", "diff", "--exit-code", "HEAD", "--", "data/"], check=True)
    print("Historical audit rows, existing URLs, contacts and source files preserved")

if __name__ == "__main__":
    main()
