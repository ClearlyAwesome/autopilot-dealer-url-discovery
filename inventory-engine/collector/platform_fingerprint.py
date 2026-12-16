"""Offline platform hints for already permitted dealership HTML; no network."""
import re
from urllib.parse import urlsplit
from html.parser import HTMLParser
MARKERS={
    "dealercom":("dealer.com","dealerddc.com","ddc-cdn.com"),
    "dealeron":("dealeron.com","dealeroncdn.com"),
    "dealerinspire":("dealerinspire.com","di-uploads-pod"),
    "remora":("remora.com","remorainc.com"),
}
class Assets(HTMLParser):
    def __init__(self):
        super().__init__(); self.hosts=set(); self.generators=[]
    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs)
        if tag in ("script","link","img"):
            url=attrs.get("src") or attrs.get("href") or ""
            try:
                host=urlsplit(url).hostname
                if host: self.hosts.add(host.lower())
            except ValueError: pass
        if tag=="meta" and attrs.get("name","").lower()=="generator":
            self.generators.append(attrs.get("content","").lower())
def fingerprint(html):
    parser=Assets(); parser.feed(html)
    hits={}
    for platform,markers in MARKERS.items():
        evidence=sorted(h for h in parser.hosts if any(h==m or h.endswith("."+m) for m in markers))
        if any(platform in g.replace(" ","").replace(".","") for g in parser.generators): evidence.append("generator")
        if evidence: hits[platform]=evidence
    return {"platformHint":next(iter(hits)) if len(hits)==1 else None,"evidence":hits}
if __name__=="__main__":
    assert fingerprint('<script src="https://cdn.dealeron.com/a.js"></script>')["platformHint"]=="dealeron"
    assert fingerprint('<script src="https://cdn.dealer.com/a.js"></script>')["platformHint"]=="dealercom"
    assert fingerprint('<script src="https://cdn.dealerinspire.com/a.js"></script>')["platformHint"]=="dealerinspire"
    assert fingerprint('<img src="https://dealeron.com.example.invalid/a.jpg">')["platformHint"] is None
    assert fingerprint('<script src="https://cdn.dealeron.com/a.js"></script><script src="https://cdn.dealer.com/a.js"></script>')["platformHint"] is None
    print("PASS platform fingerprint fixtures")
