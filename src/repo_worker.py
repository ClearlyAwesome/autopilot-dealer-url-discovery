#!/usr/bin/env python3
"""Credential-free GitHub Actions worker; writes research to this repository."""
import argparse
import csv
import datetime as dt
import glob
import json
import os
from pathlib import Path
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from discover import inspect, eligible, now_utc, Result, inventory_rejected
from dataclasses import asdict
from urllib.parse import urlsplit
import hashlib

FIELDS = ["Sheet Row", "Source ID", "Dealership", "Website", "Checked At UTC", "Status",
          "New Inventory URL", "Used Inventory URL", "New Evidence", "Used Evidence",
          "Final Homepage", "Notes", "Lease Specials URL", "Lease Evidence", "Lease Checked At UTC"]
RESULT_FIELDS = ["Sheet Row", "Source ID", "Dealership", "Website", "New Inventory URL",
                 "Used Inventory URL", "Lease Specials URL", "New Evidence", "Used Evidence",
                 "Lease Evidence", "Checked At UTC", "Status", "Lease Checked At UTC"]


def read_csv(path):
    if not Path(path).exists():
        return []
    with open(path, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def write_csv(path, headers, rows):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    tmp = str(path) + ".tmp"
    with open(tmp, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=headers, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    os.replace(tmp, path)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--batch-size", type=int, default=100)
    p.add_argument("--workers", type=int, default=10)
    p.add_argument('--partition', type=int, default=0)
    p.add_argument('--partitions', type=int, default=1)
    p.add_argument('--research-output')
    p.add_argument('--merge-artifacts', nargs='+')
    args = p.parse_args()
    if args.merge_artifacts and (args.research_output or args.partitions != 1):
        p.error('Merge mode cannot be combined with partitioned research')
    if not 0 <= args.partition < args.partitions <= 3:
        p.error('Invalid partition configuration')
    if args.partitions > 1 and not args.research_output:
        p.error('Partitioned research must use artifact-only output')
    sources = sorted(glob.glob("data/dealers-*.csv"))
    if not sources:
        raise RuntimeError("No data/dealers-*.csv source files found")
    rows = []
    for path in sources:
        for row in read_csv(path):
            try:
                row_num = int(row["Sheet Row"])
            except (ValueError, KeyError):
                continue
            if row.get("Dealership", "").strip():
                rows.append((row_num, row))
    if not rows:
        raise RuntimeError("Source dealership directory is empty")
    rows.sort()
    if len({r for r, _ in rows}) != len(rows):
        raise RuntimeError("Duplicate sheet row numbers in source files")

    audit = read_csv("results/audit.csv")
    found = read_csv("results/discoveries.csv")
    by_row = {int(x["Sheet Row"]): x for x in found if x.get("Sheet Row", "").isdigit()}
    history = defaultdict(list)
    for x in audit:
        if x.get("Sheet Row", "").isdigit():
            history[int(x["Sheet Row"])].append((x.get("Checked At UTC"), x.get("Status")))

    lease_checked = set()
    for entry in audit:
        if entry.get("Sheet Row", "").isdigit() and entry.get("Lease Checked At UTC"):
            lease_checked.add(int(entry["Sheet Row"]))
    for number, row in rows:
        if number in by_row:
            old = by_row[number]
            for col in ("New Inventory URL", "Used Inventory URL", "Lease Specials URL"):
                if old.get(col):
                    row[col] = old[col]
    now = now_utc()
    todo = [(number, row) for number, row in rows
            if eligible(number, row, history, now, lease_checked=number in lease_checked)]
    # Prioritize first-time coverage before retries; never waste the primary queue on repeat failures.
    phone_ids = {int(x["Sheet Row"]) for x in read_csv("results/phones.csv")}
    contact_ids = {int(x["Sheet Row"]) for x in read_csv("results/contacts.csv") if x.get("Email") and x.get("Contact Form URL")}
    todo.sort(key=lambda item: (item[0] in history, -sum(not item[1].get(k) for k in ("New Inventory URL", "Used Inventory URL", "Lease Specials URL")) - int(item[0] not in phone_ids) - int(item[0] not in contact_ids), item[0]))
    if args.partitions > 1:
        def partition(item):
            host = urlsplit(item[1].get('Website', '') or '').hostname or ''
            host = host.lower().removeprefix('www.')
            return int(hashlib.sha256(host.encode()).hexdigest(), 16) % args.partitions
        todo = [item for item in todo if partition(item) == args.partition]
    selected = todo[:min(2000, max(1, args.batch_size))]
    checked = []
    if args.merge_artifacts:
        directory = dict(rows)
        seen = set()
        previous = {(int(a["Sheet Row"]), a.get("Checked At UTC")) for a in audit}
        for filename in args.merge_artifacts:
            payload = json.loads(Path(filename).read_text(encoding="utf-8"))
            if not isinstance(payload, list):
                raise RuntimeError("Invalid research artifact")
            for item in payload:
                result = Result(**item)
                number = result.number
                if type(number) is not int or number not in directory or number in seen:
                    raise RuntimeError("Unknown or duplicate artifact dealership ID")
                seen.add(number)
                if any(result.row.get(k) != directory[number].get(k) for k in ("Source ID", "Dealership", "Website")):
                    raise RuntimeError("Artifact dealership identity mismatch")
                if (number, result.checked) in previous:
                    raise RuntimeError("Artifact already committed")
                stamp = dt.datetime.fromisoformat(result.checked.replace("Z", "+00:00"))
                if stamp.tzinfo is None or stamp > now or any(
                    dt.datetime.fromisoformat(t.replace("Z", "+00:00")) >= stamp
                    for t, _ in history[number] if t
                ):
                    raise RuntimeError("Stale or invalid artifact timestamp")
                result.row = directory[number]
                checked.append(result)
        selected = checked
    else:
        with ThreadPoolExecutor(max_workers=min(20, max(1, args.workers))) as pool:
            futures = [pool.submit(inspect, number, row) for number, row in selected]
            for future in as_completed(futures):
                result = future.result()
                checked.append(result)
                print(f"Row {result.number}: {result.status}", flush=True)
    if args.research_output:
        output = Path(args.research_output)
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("x", encoding="utf-8") as f:
            json.dump([asdict(result) for result in checked], f)
        return
    from phone_discovery import append, record, FIELDS as PHONE_FIELDS
    phone_additions = []
    for result in sorted(checked, key=lambda x: x.number):
        if result.main_phone and result.number not in phone_ids:
            phone_additions.append(record(str(result.number), result.row, result.main_phone, result.sales_phone, result.phone_source, "official_website", "published_unverified", result.checked))
            phone_ids.add(result.number)
    append("results/phones.csv", PHONE_FIELDS, phone_additions)
    contact_fields = ["Sheet Row", "Source ID", "Dealership", "Website", "Email", "Role", "Email Source URL", "Email Evidence", "Contact Form URL", "Checked At UTC", "Verification"]
    contact_rows = read_csv("results/contacts.csv")
    contacts = {int(x["Sheet Row"]): x for x in contact_rows if x.get("Sheet Row", "").isdigit()}
    if len(contacts) != len(contact_rows) or len(by_row) != len(found):
        raise RuntimeError("Duplicate or invalid existing result IDs; refusing rewrite")
    for result in checked:
        if result.contact_email or result.contact_form:
            old = contacts.get(result.number, {})
            contacts[result.number] = {
                "Sheet Row": str(result.number), "Source ID": result.row.get("Source ID", ""),
                "Dealership": result.row.get("Dealership", ""), "Website": result.row.get("Website", ""),
                "Email": old.get("Email") or result.contact_email,
                "Role": old.get("Role", "") if old.get("Email") else result.contact_role,
                "Email Source URL": old.get("Email Source URL", "") if old.get("Email") else result.contact_source,
                "Email Evidence": "public website; mailbox not verified" if result.contact_email else old.get("Email Evidence", ""),
                "Contact Form URL": old.get("Contact Form URL") or result.contact_form,
                "Checked At UTC": result.checked,
                "Verification": "published_only_not_deliverability_verified" if old.get("Email") or result.contact_email else "form_url_only"
            }
    write_csv("results/contacts.csv", contact_fields, sorted(contacts.values(), key=lambda x: int(x["Sheet Row"])))
    # Preserve rejected raw observations in the audit; never promote them.
    for result in checked:
        for kind in ("new", "used"):
            candidate = getattr(result, kind)
            if candidate and inventory_rejected(candidate):
                result.notes = (result.notes + "; rejected " + kind + " inventory candidate: " + candidate).strip("; ")
                setattr(result, kind, "")
                setattr(result, kind + "_evidence", "")
    count_new = count_used = count_lease = 0
    for result in checked:
        number = result.number
        prior = by_row.get(number, {})
        row = result.row
        new = prior.get("New Inventory URL") or row.get("New Inventory URL") or result.new
        used = prior.get("Used Inventory URL") or row.get("Used Inventory URL") or result.used
        lease = prior.get("Lease Specials URL") or row.get("Lease Specials URL") or result.lease
        count_lease += bool(result.lease and not prior.get("Lease Specials URL") and not row.get("Lease Specials URL"))
        count_new += bool(result.new and not prior.get("New Inventory URL") and not row.get("New Inventory URL"))
        count_used += bool(result.used and not prior.get("Used Inventory URL") and not row.get("Used Inventory URL"))
        if result.new or result.used or result.lease or prior:
            by_row[number] = {
                "Sheet Row": str(number), "Source ID": row.get("Source ID", ""),
                "Dealership": row.get("Dealership", ""), "Website": row.get("Website", ""),
                "New Inventory URL": new, "Used Inventory URL": used,
                "Lease Specials URL": lease,
                "New Evidence": result.new_evidence or prior.get("New Evidence", ""),
                "Used Evidence": result.used_evidence or prior.get("Used Evidence", ""),
                "Lease Evidence": result.lease_evidence or prior.get("Lease Evidence", ""),
                "Checked At UTC": result.checked, "Status": result.status,
                "Lease Checked At UTC": result.checked
            }
    audit.extend(dict(zip(FIELDS, result.audit())) for result in sorted(checked, key=lambda x: x.number))
    write_csv("results/audit.csv", FIELDS, audit)
    write_csv("results/discoveries.csv", RESULT_FIELDS, sorted(by_row.values(), key=lambda x: int(x["Sheet Row"])))

    row_index = dict(rows)
    base_both = sum(bool(row.get("New Inventory URL")) and bool(row.get("Used Inventory URL")) for _, row in rows)
    base_new = sum(bool(row.get("New Inventory URL")) for _, row in rows)
    base_used = sum(bool(row.get("Used Inventory URL")) for _, row in rows)
    new_count = base_new + sum(bool(x.get("New Inventory URL")) and not row_index[int(x["Sheet Row"])].get("New Inventory URL") for x in by_row.values())
    used_count = base_used + sum(bool(x.get("Used Inventory URL")) and not row_index[int(x["Sheet Row"])].get("Used Inventory URL") for x in by_row.values())
    lease_count = sum(bool(row.get("Lease Specials URL")) for _, row in rows) + sum(
        bool(x.get("Lease Specials URL")) and not row_index[int(x["Sheet Row"])].get("Lease Specials URL")
        for x in by_row.values())
    both_count = base_both + sum(
        bool(x.get("New Inventory URL") or row_index[int(x["Sheet Row"])].get("New Inventory URL"))
        and bool(x.get("Used Inventory URL") or row_index[int(x["Sheet Row"])].get("Used Inventory URL"))
        and not (row_index[int(x["Sheet Row"])].get("New Inventory URL") and row_index[int(x["Sheet Row"])].get("Used Inventory URL"))
        for x in by_row.values())
    unique_checked = len(history)
    never_checked = sum(number not in history for number, _ in rows)
    summary = {
        "unique_dealerships_checked_before_run": unique_checked,
        "unique_dealerships_checked_total": len(set(history) | {r.number for r in checked}),
        "never_checked_remaining": max(0, never_checked - sum(r.number not in history for r in checked)),
        "directory_coverage_percent": round(100 * len(set(history) | {r.number for r in checked}) / len(rows), 2),
        "last_run_utc": now.isoformat(timespec="seconds"),
        "total_dealerships": len(rows),
        "checked_this_run": len(checked),
        "attempts_to_date": len(audit),
        "new_urls_added_this_run": count_new,
        "used_urls_added_this_run": count_used,
        "lease_urls_added_this_run": count_lease,
        "new_urls_total": new_count,
        "used_urls_total": used_count,
        "lease_urls_total": lease_count,
        "dealerships_with_both_urls": both_count,
        "contact_emails_total": sum(bool(x.get("Email")) for x in contacts.values()),
        "contact_forms_total": sum(bool(x.get("Contact Form URL")) for x in contacts.values()),
        "contact_emails_found_this_run": sum(bool(x.contact_email) for x in checked),
        "remaining_to_research": max(0, len(todo) - len(selected)),
        "blocked_or_restricted_this_run": sum(r.status in {"robots_blocked", "homepage_blocked", "homepage_rate_limited", "robots_rate_limited"} for r in checked),
        "status_counts": dict(Counter(r.status for r in checked)),
        "note": "URLs collected in GitHub results/discoveries.csv; Google Sheet not automatically synced."
    }
    Path("results").mkdir(exist_ok=True)
    Path("results/progress.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    Path("results/PROGRESS.md").write_text(
        "# Auto Pilot inventory URL discovery\n\n"
        f"Last run (UTC): **{summary['last_run_utc']}**\n\n"
        f"- Dealerships in directory: **{len(rows):,}**\n"
        f"- Dealerships with both URLs: **{both_count:,}**\n"
        f"- New inventory URLs: **{new_count:,}**\n"
        f"- Used inventory URLs: **{used_count:,}**\n"
        f"- Lease specials URLs: **{lease_count:,}**\n"
        f"- Dealerships checked this run: **{len(checked)}**\n"
        f"- Total checks logged: **{len(audit):,}**\n"
        f"- Unique dealerships researched: **{summary['unique_dealerships_checked_total']:,}** ({summary['directory_coverage_percent']}%)\n"
        f"- Never checked remaining: **{summary['never_checked_remaining']:,}**\n"
        f"- Public emails: **{summary['contact_emails_total']:,}**; contact forms: **{summary['contact_forms_total']:,}**\n"
        f"- New links found this run: **{count_new}**\n"
        f"- Used links found this run: **{count_used}**\n"
        f"- Lease specials links found this run: **{count_lease}**\n\n"
        "Results: [discovered URLs](discoveries.csv) · [public contacts](contacts.csv) · [audit](audit.csv)\n\n"
        "Results are stored in GitHub. Google Sheets synchronization is not enabled.\n",
        encoding="utf-8"
    )
    print(json.dumps(summary, indent=2))
    with open(os.environ.get("GITHUB_STEP_SUMMARY", os.devnull), "a", encoding="utf-8") as f:
        f.write(Path("results/PROGRESS.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
