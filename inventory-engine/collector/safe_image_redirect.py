"""Bounded HTTPS image retrieval. Cross-host redirects fail closed unless explicitly reviewed."""
import http.client
import ipaddress
import socket
import ssl
import time
from urllib.parse import urlsplit, urljoin

MAX_REDIRECTS=3
MAX_BYTES=8000000
# Pilot-only exact pair. Repeated live redirects plus independent evidence
# of DealerWebsites vehicle-photo tooling using both hosts:
# https://chrome-stats.com/d/obahmmnnholklfobjilohfgdhjglfefi
# https://extensiondownloader.com/extension/obahmmnnholklfobjilohfgdhjglfefi
# Not proof of storage ownership or commercial display rights.
APPROVED_CDN_PAIRS=frozenset({("images.dealerwebsite.com","dtimages.blob.core.windows.net")})
class ImageFetchError(Exception):
    def __init__(self, category, host=None):
        super().__init__(category)
        self.category=category
        self.host=host

def validate(url):
    if len(url)>4096 or any(ord(c)<33 or ord(c)==127 for c in url) or "\\" in url:
        raise ImageFetchError("invalid_url")
    try:
        p=urlsplit(url)
        if p.scheme!="https" or not p.hostname or p.username is not None or p.password is not None or p.port not in (None,443) or p.fragment or not p.hostname.isascii() or "." not in p.hostname or p.hostname.endswith("."):
            raise ImageFetchError("invalid_url")
        try: ipaddress.ip_address(p.hostname)
        except ValueError: pass
        else: raise ImageFetchError("ip_literal")
    except ValueError: raise ImageFetchError("invalid_url") from None
    return p

def public_addresses(host):
    addresses=socket.getaddrinfo(host,443,type=socket.SOCK_STREAM)
    if not addresses: raise ImageFetchError("dns_empty")
    for family,_,_,_,address in addresses:
        ip=ipaddress.ip_address(address[0])
        if not ip.is_global or ip.is_multicast or ip.is_reserved or ip.is_loopback or ip.is_link_local or getattr(ip,"ipv4_mapped",None):
            raise ImageFetchError("nonpublic_dns")
    return addresses

class PinnedHTTPS(http.client.HTTPSConnection):
    def __init__(self,host,addresses,timeout):
        super().__init__(host,443,timeout=timeout,context=ssl.create_default_context())
        self.addresses=addresses
    def connect(self):
        # Connect to the exact checked DNS result, not a second lookup.
        family,kind,proto,_,address=self.addresses[0]
        raw=socket.socket(family,kind,proto)
        try:
            raw.settimeout(self.timeout)
            raw.connect(address)
            self.sock=self._context.wrap_socket(raw,server_hostname=self.host)
        except BaseException:
            raw.close()
            raise

def fetch_image(url,blocked,query_check=lambda url:None,connection=PinnedHTTPS,resolver=public_addresses):
    first=validate(url).hostname
    current=url
    seen=set()
    deadline=time.monotonic()+30
    for hop in range(MAX_REDIRECTS+1):
        p=validate(current)
        if p.hostname in blocked: raise ImageFetchError("blocked_host")
        if p.hostname!=first and (first,p.hostname) not in APPROVED_CDN_PAIRS:
            # Record hostname only for independent review, never query values.
            raise ImageFetchError("redirect_host_review",p.hostname)
        query_check(current)
        if current in seen: raise ImageFetchError("redirect_loop")
        seen.add(current)
        remaining=deadline-time.monotonic()
        if remaining<=0: raise ImageFetchError("deadline")
        conn=connection(p.hostname,resolver(p.hostname),min(12,remaining))
        try:
            conn.request("GET",(p.path or "/")+("?"+p.query if p.query else ""),headers={"Accept":"image/jpeg,image/png,image/webp,image/gif","User-Agent":"AutoPilotInventoryEvaluation/0.1","Accept-Encoding":"identity"})
            response=conn.getresponse()
            if response.status in (401,403,429):
                blocked.add(p.hostname)
                raise ImageFetchError(str(response.status))
            if response.getheader("cf-mitigated","").lower()=="challenge": raise ImageFetchError("challenge")
            if response.status in (301,302,303,307,308):
                location=response.getheader("Location")
                if not location or hop>=MAX_REDIRECTS: raise ImageFetchError("redirect_limit_or_missing")
                if any(ord(c)<33 or ord(c)==127 for c in location) or "\\" in location: raise ImageFetchError("invalid_redirect")
                current=urljoin(current,location)
                continue
            if response.status!=200: raise ImageFetchError(str(response.status))
            mime=response.getheader("Content-Type","").split(";")[0].strip().lower()
            if mime not in ("image/jpeg","image/png","image/webp","image/gif"): raise ImageFetchError("invalid_image_response")
            if response.getheader("Content-Encoding","identity").lower()!="identity": raise ImageFetchError("encoded_response")
            length=response.getheader("Content-Length")
            if length and (not length.isdigit() or int(length)>MAX_BYTES): raise ImageFetchError("body_limit")
            data=bytearray()
            while True:
                remaining=deadline-time.monotonic()
                if remaining<=0: raise ImageFetchError("deadline")
                if conn.sock: conn.sock.settimeout(min(12,remaining))
                chunk=response.read1(min(65536,MAX_BYTES+1-len(data)))
                if not chunk: break
                data.extend(chunk)
                if len(data)>MAX_BYTES: raise ImageFetchError("body_limit")
            return bytes(data),hop
        finally:
            conn.close()
    raise ImageFetchError("redirect_limit")
