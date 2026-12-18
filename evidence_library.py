"""Private source bookmarks. Never writes third-party search output."""
import sqlite3
from pathlib import Path
from datetime import datetime, timezone
from urllib.parse import urlsplit

HUBS=[
    ("BidMachine publisher case studies","https://www.bidmachine.com/blog-categories/case-study","Fill, CPM, bidding and regional demand"),
    ("Google AdMob resources","https://admob.google.com/home/resources/","In-app formats, mediation, revenue and retention"),
    ("BIGO Ads case articles","https://bigoads.com/resources/case","Check whether each case is acquisition, monetization, or both"),
    ("Apple Ads success stories","https://ads.apple.com/app-store/success-stories","Acquisition and returning-player campaigns; not in-app yield"),
]
KINDS=("Monetization", "Acquisition", "Mixed", "Product or placement", "Other")

class Bookmarks:
    def __init__(self,path="publisher_signal.sqlite"):
        self.path=Path(path)
    def save(self, url, title, publisher, kind, tag, date, note):
        p=urlsplit(url.strip())
        if p.scheme!="https" or not p.hostname or p.username or p.password:
            raise ValueError("Use the direct HTTPS source link.")
        if not title.strip() or not publisher.strip() or kind not in KINDS:
            raise ValueError("A title, publisher and source type are required.")
        if date: datetime.strptime(date,"%Y-%m-%d")
        data=(p.geturl(),title.strip()[:200],publisher.strip()[:100],kind,tag.strip()[:120],date,note.strip()[:500],
              datetime.now(timezone.utc).date().isoformat())
        with sqlite3.connect(self.path) as c:
            c.execute("CREATE TABLE IF NOT EXISTS bookmarks (url TEXT PRIMARY KEY,title TEXT,publisher TEXT,kind TEXT,tag TEXT,published TEXT,note TEXT,reviewed TEXT)")
            c.execute("INSERT INTO bookmarks VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(url) DO UPDATE SET title=excluded.title,publisher=excluded.publisher,kind=excluded.kind,tag=excluded.tag,published=excluded.published,note=excluded.note,reviewed=excluded.reviewed",data)
    def find(self, query="", limit=25):
        if not self.path.is_file(): return []
        with sqlite3.connect(self.path) as c:
            c.row_factory=sqlite3.Row
            found=c.execute("SELECT * FROM bookmarks WHERE instr(lower(publisher||' '||tag||' '||title),lower(?))>0 ORDER BY coalesce(nullif(published,''),reviewed) DESC,url LIMIT ?",(query.strip(),limit))
            return [dict(r) for r in found]
