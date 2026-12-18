"""Read only published transparency endpoints; retain domain candidates, never seller records."""

import io
import sqlite3
import tempfile
import time
from contextlib import closing, contextmanager
from pathlib import Path

import ijson
from ijson.common import JSONError
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener

TARGET = 1_000_000
LARGE_FEED = 'Google'
SOURCES = {
    "AppLovin": "https://api.applovin.com/sellers.json",
    "Unity": "https://unity.com/sellers.json",
    "Mintegral": "https://www.mintegral.com/sellers.json",
    "Digital Turbine": "https://www.digitalturbine.com/sellers.json",
    "Index Exchange": "https://cdn.indexexchange.com/sellers.json",
    "Google": "https://storage.googleapis.com/adx-rtb-dictionaries/sellers.json",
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


class BudgetedReader:
    def __init__(self, response, max_bytes, seconds=75):
        self.response, self.remaining = response, max_bytes
        self.deadline = time.monotonic() + seconds

    def read(self, size=65536):
        if size == 0:
            return b""
        if time.monotonic() > self.deadline:
            raise TimeoutError("Feed took too long")
        data = self.response.read1(min(size if size > 0 else 65536, self.remaining + 1))
        self.remaining -= len(data)
        if self.remaining < 0:
            raise ValueError("Feed exceeded size budget")
        return data


@contextmanager
def open_feed(url, max_bytes):
    if url not in {*SOURCES.values(), PSL}:
        raise ValueError("Source not on the directory allowlist")
    req = Request(url, headers={"User-Agent": "PublisherSignal/1.1 (public seller transparency directory)",
                                "Accept-Encoding": "identity"})
    with build_opener(NoRedirect()).open(req, timeout=12) as response:
        yield BudgetedReader(response, max_bytes)


def _domains(stream, suffixes):
    for item in ijson.items(stream, "sellers.item", buf_size=65536):
        if (isinstance(item, dict) and str(item.get("seller_type", "")).strip().upper() == "PUBLISHER"
            and item.get("is_confidential") in (None, 0, False, "0")):
            domain = suffixes.domain(item.get("domain"))
            if domain:
                yield domain


def parse_feed(raw, suffixes):
    domains = set(_domains(io.BytesIO(raw), suffixes))
    if not domains:
        raise ValueError("No eligible domains in feed")
    return domains


class Directory:
    """Disk-backed snapshot of domains only, readable from any Streamlit session thread."""
    def __init__(self):
        self._temp = tempfile.TemporaryDirectory(prefix="publisher-signal-domains-")
        self._path = Path(self._temp.name) / "domains.sqlite"
        self.checked = datetime.now(timezone.utc).isoformat(timespec="seconds")
        self.counts, self.failed, self.total = {}, {}, 0

    def _db(self):
        return sqlite3.connect(self._path)

    def query(self, term="", feed="", *, page=1, page_size=100, only_count=False):
        term = str(term).lower()[:100]
        page_size = max(1, min(100, int(page_size)))
        filtered = "instr(domain, ?) > 0" if term else "1"
        args = [term] if term else []
        if feed:
            filtered += " AND mask & ? != 0"
            args.append(1 << tuple(SOURCES).index(feed) if feed in SOURCES else 0)
        with closing(self._db()) as db:
            count = (db.execute("SELECT count(*) FROM directory WHERE " + filtered, args).fetchone()[0]
                     if term or feed else self.total)
            if only_count or not count:
                return count, []
            page = max(1, min(int(page), (count - 1) // page_size + 1))
            result = db.execute("SELECT domain, mask FROM directory WHERE " + filtered
                                + " ORDER BY domain LIMIT ? OFFSET ?", (*args,page_size,(page-1)*page_size))
            return count, [(domain, ", ".join(name for i, name in enumerate(SOURCES)
                                                if mask & (1 << i))) for domain, mask in result]


def build_directory(opener=open_feed, sources=None):
    requested = tuple(SOURCES) if sources is None else tuple(sources)
    if any(name not in SOURCES for name in requested):
        raise ValueError("Unknown source")
    with opener(PSL, 500_000) as stream:
        # PSL is small. Keep independent limits in the transport and parser.
        suffixes = Suffixes(b"".join(iter(lambda: stream.read(65536), b"")).decode("utf-8"))
    directory = Directory()
    with closing(directory._db()) as db:
        db.execute("CREATE TABLE directory (domain TEXT PRIMARY KEY, mask INTEGER NOT NULL) WITHOUT ROWID")
        db.execute("CREATE TEMP TABLE current_feed (domain TEXT PRIMARY KEY) WITHOUT ROWID")
        # Load smaller sources first. Each feed commits independently; partial reads are discarded.
        for name in requested:
            mask = 1 << tuple(SOURCES).index(name)
            try:
                with db, opener(SOURCES[name], 160_000_000 if name == LARGE_FEED else 8_000_000) as stream:
                    db.execute("DELETE FROM current_feed")
                    db.executemany("INSERT OR IGNORE INTO current_feed VALUES (?)",
                                   ((d,) for d in _domains(stream, suffixes)))
                    count = db.execute("SELECT count(*) FROM current_feed").fetchone()[0]
                    if not count:
                        raise ValueError("Feed did not contain eligible domains")
                    db.execute("INSERT INTO directory SELECT domain, ? FROM current_feed WHERE 1 "
                               "ON CONFLICT(domain) DO UPDATE SET mask = directory.mask | excluded.mask", (mask,))
                directory.counts[name] = count
            except (OSError, ValueError, JSONError) as exc:
                directory.failed[name] = type(exc).__name__
        directory.total = db.execute("SELECT count(*) FROM directory").fetchone()[0]
    return directory

