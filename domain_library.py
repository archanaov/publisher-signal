"""Read only published transparency endpoints; retain domain candidates, never seller records."""

import json
import re
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener

LIMIT = 10_000
SOURCES = {
    "AppLovin": "https://api.applovin.com/sellers.json",
    "Unity": "https://unity.com/sellers.json",
    "Mintegral": "https://www.mintegral.com/sellers.json",
}
PSL = "https://publicsuffix.org/list/public_suffix_list.dat"
LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\Z")
SHARED = {"google.com", "facebook.com", "linkedin.com", "apple.com",
          "bit.ly", "linktr.ee", "github.com", "youtube.com", "example.com",
          "example.org", "example.net", "wikipedia.org", "t.me"}

def ascii_host(value):
    if not isinstance(value, str) or len(value) > 253:
        return ""
    try:
        host = value.strip().rstrip(".").lower().encode("idna").decode("ascii")
    except UnicodeError:
        return ""
    return host if all(LABEL.fullmatch(p) for p in host.split(".")) else ""

class Suffixes:
    def __init__(self, text):
        self.exact, self.wild, self.exceptions, self.roots = set(), set(), set(), set()
        for line in text.splitlines():
            line = line.strip()
            if not line or line.startswith("//"):
                continue
            value = ascii_host(line.removeprefix("!").removeprefix("*."))
            if not value:
                continue
            target = self.exceptions if line.startswith("!") else self.wild if line.startswith("*.") else self.exact
            target.add(value)
            self.roots.add(value.rsplit(".", 1)[-1])
        if len(self.roots) < 1000:
            raise ValueError("Public Suffix List incomplete")

    def domain(self, value):
        parts = ascii_host(value).split(".")
        if len(parts) < 2 or parts[-1] not in self.roots:
            return ""
        size = 1
        for i in range(len(parts)):
            tail = ".".join(parts[i:])
            if tail in self.exceptions:
                size = len(parts) - i - 1
                break
            if tail in self.exact:
                size = max(size, len(parts) - i)
            if i > 0 and tail in self.wild:
                size = max(size, len(parts) - i + 1)
        if size >= len(parts):
            return ""
        root = ".".join(parts[-size-1:])
        return "" if root in SHARED else root

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise HTTPError(req.full_url, code, "Unexpected redirect", headers, None)

def fetch(url, max_bytes):
    if url not in {*SOURCES.values(), PSL}:
        raise ValueError("Source not on the directory allowlist")
    req = Request(url, headers={"User-Agent": "PublisherSignal/1.0 (public seller transparency directory)"})
    with build_opener(NoRedirect()).open(req, timeout=9) as response:
        data = response.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ValueError("Feed exceeds byte budget")
    return data

def parse_feed(raw, suffixes):
    rows = json.loads(raw)["sellers"]
    if not isinstance(rows, list) or not rows:
        raise ValueError("Feed is empty or malformed")
    result = set()
    for item in rows:
        if (isinstance(item, dict) and item.get("seller_type") == "PUBLISHER"
            and item.get("is_confidential") in (None, 0, False, "0")):
            domain = suffixes.domain(item.get("domain"))
            if domain:
                result.add(domain)
    if not result:
        raise ValueError("No eligible domains in feed")
    return result

def build_directory(fetcher=fetch):
    def get_source(name, url, suffixes):
        try:
            return name, parse_feed(fetcher(url, 8_000_000), suffixes)
        except (OSError, ValueError, KeyError, TypeError):
            return name, None

    suffixes = Suffixes(fetcher(PSL, 500_000).decode("utf-8"))
    domains = defaultdict(set)
    counts, failed = {}, []
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs = [pool.submit(get_source, name, url, suffixes) for name, url in SOURCES.items()]
        for job in jobs:
            name, result = job.result()
            if result is None:
                failed.append(name)
                continue
            counts[name] = len(result)
            for domain in result:
                domains[domain].add(name)
    # First keep multi-feed entries; then sample consistently across single-feed domains.
    import hashlib
    order = sorted(domains, key=lambda d: (-len(domains[d]), hashlib.sha256(d.encode()).digest()))
    return {"domains": tuple(sorted((d, tuple(sorted(domains[d]))) for d in order[:LIMIT])),
            "eligible":len(domains), "counts":counts, "failed":failed,
            "checked":datetime.now(timezone.utc).isoformat(timespec="seconds")}
