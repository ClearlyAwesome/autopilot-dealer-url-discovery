"""Read-only, rights-scoped contact discovery. No submissions or guessed addresses."""
import argparse
import csv
import datetime as dt
import glob
import json
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit, unquote

RELEASE = "2026-11-18.0"
LICENSES = {"cdla-permissive-2.0", "cc0-1.0"}
STATES = set("AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY".split())
ROLE = re.compile(r"^(?:(?:internet|online|vehicle|auto|new|used)[._-]?)?sales(?:[._-][a-z0-9]+)?$|^(?:bdc|internet|leads?|inquiries|info|contact|customerservice)(?:[._-][a-z0-9]+)?$", re.I)
EMAIL = re.compile(r"(?<![\w.+-])[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}(?![\w.-])", re.I)
CONTACT = re.compile(r"contact|internet.sales|sales.department|meet.our.team|staff|about.us", re.I)
EXCLUDE = re.compile(r"service|parts|finance|credit|employment|career|privacy|unsubscribe|collision|body.shop", re.I)
PLATFORMS = {"dealer.com": "Dealer.com", "dealerinspire.com": "Dealer Inspire", "dealeron.com": "DealerOn", "dealereprocess.com": "Dealer eProcess", "dealercenter.com": "DealerCenter", "foxdealer.com": "Fox Dealer", "dealerfire.com": "DealerFire", "remorainc.com": "Remora", "carsforsale.com": "Carsforsale.com"}

def hostname(url):
    try:
        p = urlsplit(url)
        if p.scheme not in {"http", "https"} or p.username or p.password or p.port not in (None, 80, 443):
            return ""
        h = (p.hostname or "").lower().removeprefix("www.")
        return h if re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,63}", h) and not h.endswith((".local", ".internal", ".test")) else ""
    except ValueError:
        return ""

def allowed_row(row):
    if not (row.get("Source ID", "").startswith("overture:") and row.get("Source Release") == RELEASE
            and row.get("Country") == "US" and row.get("State") in STATES and row.get("City")
            and row.get("Dealership") and hostname(row.get("Website", ""))):
        return False
    try:
        provenance = json.loads(row.get("Source Provenance", ""))
        return (isinstance(provenance, list) and bool(provenance) and all(
            isinstance(p, dict) and isinstance(p.get("license"), str) and p["license"].lower() in LICENSES
            and "foursquare" not in json.dumps(p).lower() for p in provenance))
    except (ValueError, TypeError):
        return False

def email_class(address, site, city):
    m = EMAIL.fullmatch(address)
    if not m:
        return None
    local, domain = address.lower().split("@")
    city_token = re.sub(r"[^a-z0-9]", "", city.lower())
    if city_token and local == "sales" and domain == city_token + ".com":
        return None
    if not ROLE.fullmatch(local) or EXCLUDE.search(local):
        return None
    if local.startswith(("bdc", "internet", "online")):
        role = "internet_bdc_candidate"
    elif local.startswith("lead"):
        role = "lead_email_candidate"
    elif "sales" in local:
        role = "sales_candidate"
    else:
        role = "general"
    return role, "dealer_domain_candidate" if domain == hostname(site) or domain.endswith("." + hostname(site)) else "external_domain_review"

class Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links, self.emails, self.assets, self.forms = [], [], [], []
        self.hidden = 0
        self.anchor = None
        self.form = None
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ("script", "style"):
            self.hidden += 1
        if tag in ("script", "iframe", "link"):
            self.assets.append(a.get("src") or a.get("href") or "")
        if tag == "a":
            href = a.get("href") or ""
            self.anchor = [href, ""]
            if href.lower().startswith("mailto:"):
                self.emails.append((unquote(href[7:].split("?")[0]), "mailto"))
        if tag == "form":
            self.form = {"fields": [], "action": a.get("action") or ""}
            self.forms.append(self.form)
        elif self.form is not None and tag in ("input", "textarea", "select"):
            self.form["fields"].append(" ".join(a.get(k) or "" for k in ("name", "id", "type", "placeholder", "aria-label")).lower())
    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.hidden = max(0, self.hidden - 1)
        if tag == "a" and self.anchor is not None:
            self.links.append(self.anchor)
            self.anchor = None
        if tag == "form":
            self.form = None
    def handle_data(self, text):
        if not self.hidden:
            self.emails.extend((e, "visible_text") for e in EMAIL.findall(text))
            if self.anchor is not None:
                self.anchor[1] += text

def platform(page, base):
    evidence = {}
    for asset in page.assets:
        h = hostname(urljoin(base, asset))
        for domain, name in PLATFORMS.items():
            if h == domain or h.endswith("." + domain):
                evidence[name] = h
    if len(evidence) == 1:
        return next(iter(evidence.items()))
    return "unknown", ""

def parse_page(html, url, city):
    page = Page()
    page.feed(html)
    out = {}
    for raw, evidence in page.emails:
        address = raw.strip(" .,;:<>[]()").lower()
        classification = email_class(address, url, city)
        if classification:
            role, domain_status = classification
            out.setdefault(address, {"email": address, "role": role, "domain_status": domain_status, "source_url": url,
                                      "evidence": evidence, "verification": "published_unverified"})
    links = []
    for raw, label in page.links:
        candidate = urljoin(url, raw)
        path = urlsplit(candidate).path
        if hostname(candidate) == hostname(url) and candidate != url and CONTACT.search(path + " " + label) and not EXCLUDE.search(path + " " + label):
            clean = candidate.split("#")[0]
            if clean not in links:
                links.append(clean)
    name, evidence = platform(page, url)
    form = None
    if CONTACT.search(urlsplit(url).path) and not EXCLUDE.search(urlsplit(url).path):
        visible = any(re.search(r"email", " ".join(f["fields"])) and re.search(r"message|comment|phone|question", " ".join(f["fields"])) for f in page.forms)
        if visible:
            form = {"url": url, "platform": name, "platform_evidence_host": evidence,
                    "verification": "contact_form_markup_observed_not_submitted"}
        else:
            form = {"url": url, "platform": name, "platform_evidence_host": evidence,
                    "verification": "contact_page_observed_form_unconfirmed"}
    return list(out.values()), links, form

def research(row, fetcher):
    now = dt.datetime.now(dt.timezone.utc).isoformat()
    emails, forms = {}, {}
    base = row["Website"]
    status = "checked"
    try:
        html, final = fetcher(base)
        if hostname(final) != hostname(base):
            raise ValueError("redirect_domain_mismatch")
        candidates, links, form = parse_page(html, final, row["City"])
        for e in candidates:
            emails[e["email"]] = e
        if form:
            forms[form["url"]] = form
        for link in sorted(links, key=lambda x: ("contact" not in x.lower(), x))[:4]:
            try:
                html, url = fetcher(link)
                if hostname(url) != hostname(base):
                    continue
                candidates, _, form = parse_page(html, url, row["City"])
                for e in candidates:
                    emails.setdefault(e["email"], e)
                if form:
                    forms[form["url"]] = form
            except Exception:
                status = "partial"
    except Exception as exc:
        status = "blocked_or_unavailable:" + type(exc).__name__
    return {"source_id": row["Source ID"], "name": row["Dealership"], "website": base,
            "city": row["City"], "state": row["State"], "address": row.get("Address", ""),
            "zip": row.get("ZIP", ""), "source_release": RELEASE, "source_provenance": json.loads(row["Source Provenance"]),
            "checked_at": now, "status": status, "emails": list(emails.values()), "forms": list(forms.values()),
            "contact_reuse_status": "review_required", "delivery_authorized": False}

def read_rows():
    seen = set()
    for filename in sorted(glob.glob("data/dealers-expansion-*.csv")):
        with open(filename, encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                if allowed_row(row) and row["Source ID"] not in seen:
                    seen.add(row["Source ID"])
                    yield row

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--batch", type=int, default=60)
    p.add_argument("--workers", type=int, default=6)
    p.add_argument("--checkpoint", default="contact-research/checkpoint.json")
    p.add_argument("--output", default="contact-research")
    p.add_argument("--revision", required=True)
    args = p.parse_args()
    from discover import fetch
    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=True)
    checkpoint = Path(args.checkpoint)
    previous = json.loads(checkpoint.read_text()) if checkpoint.exists() else {}
    if not isinstance(previous, dict):
        raise ValueError("Invalid checkpoint")
    rows = list(read_rows())
    rows.sort(key=lambda r: (previous.get(r["Source ID"], ""), r["Source ID"]))
    selected = rows[:max(1, min(200, args.batch))]
    with ThreadPoolExecutor(max_workers=max(1, min(8, args.workers))) as pool:
        results = list(pool.map(lambda r: research(r, fetch), selected))
    for r in results:
        previous[r["source_id"]] = r["checked_at"]
    checkpoint.write_text(json.dumps(previous, sort_keys=True))
    (out / "observations.json").write_text(json.dumps({"schema_version": 1, "source_revision": args.revision,
        "scope": "approved Overture candidate targets only; website observations require separate reuse and routing verification",
        "observations": results}, indent=2))
    summary = {"eligible_targets": len(rows), "checked_this_run": len(results), "checked_unique": sum(r["Source ID"] in previous for r in rows),
        "email_candidates": sum(len(r["emails"]) for r in results), "contact_pages": sum(len(r["forms"]) for r in results),
        "status_counts": dict(Counter(r["status"] for r in results)), "verified_crm_routes": 0}
    (out / "summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary))
if __name__ == "__main__":
    main()
