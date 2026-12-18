"""Private source bookmarks. Never writes third-party search output."""
import json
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

FIELDS=("url","title","publisher","kind","tag","published","note","reviewed")
CREATE="CREATE TABLE IF NOT EXISTS bookmarks (url TEXT PRIMARY KEY,title TEXT,publisher TEXT,kind TEXT,tag TEXT,published TEXT,note TEXT,reviewed TEXT)"

class Bookmarks:
    def __init__(self,path="publisher_signal.sqlite"):
        self.path=Path(path)
    @staticmethod
    def _row(url, title, publisher, kind, tag, date, note):
        p=urlsplit(url.strip())
        if p.scheme!="https" or not p.hostname or p.username or p.password:
            raise ValueError("Use the direct HTTPS source link.")
        if not title.strip() or not publisher.strip() or kind not in KINDS:
            raise ValueError("A title, publisher and source type are required.")
        if date: datetime.strptime(date,"%Y-%m-%d")
        if len(url)>2048: raise ValueError("Source link is too long.")
        return (p.geturl(),title.strip()[:200],publisher.strip()[:100],kind,tag.strip()[:120],date,note.strip()[:500],
              datetime.now(timezone.utc).date().isoformat())
    def save(self, url, title, publisher, kind, tag, date, note):
        data=self._row(url,title,publisher,kind,tag,date,note)
        with sqlite3.connect(self.path) as c:
            c.execute(CREATE)
            c.execute("BEGIN IMMEDIATE")
            if not c.execute("SELECT 1 FROM bookmarks WHERE url=?",(data[0],)).fetchone() and c.execute("SELECT count(*) FROM bookmarks").fetchone()[0]>=500:
                raise ValueError("The library can hold up to 500 links.")
            c.execute("INSERT INTO bookmarks VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(url) DO UPDATE SET title=excluded.title,publisher=excluded.publisher,kind=excluded.kind,tag=excluded.tag,published=excluded.published,note=excluded.note,reviewed=excluded.reviewed",data)
    def find(self, query="", limit=25):
        if not self.path.is_file(): return []
        with sqlite3.connect(self.path) as c:
            c.row_factory=sqlite3.Row
            found=c.execute("SELECT * FROM bookmarks WHERE instr(lower(publisher||' '||tag||' '||title),lower(?))>0 ORDER BY coalesce(nullif(published,''),reviewed) DESC,url LIMIT ?",(query.strip(),limit))
            return [dict(r) for r in found]

    def backup(self):
        rows=self.find("",501)
        if len(rows)>500: raise ValueError("Bookmark backup supports up to 500 links.")
        return json.dumps({"version":1,"bookmarks":rows},ensure_ascii=False,indent=2).encode("utf-8")

    def restore(self, payload):
        if len(payload)>2_000_000: raise ValueError("Backup file is too large.")
        try:
            data=json.loads(payload)
            rows=data["bookmarks"]
            if data["version"]!=1 or not isinstance(rows,list) or len(rows)>500:
                raise ValueError()
            validated=[]
            for r in rows:
                if not isinstance(r,dict) or not all(isinstance(r.get(k),str) for k in FIELDS):
                    raise ValueError()
                datetime.strptime(r["reviewed"],"%Y-%m-%d")
                validated.append(self._row(*(r[k] for k in FIELDS[:-1]))[:-1]+(r["reviewed"],))
        except (ValueError, TypeError, KeyError) as error:
            raise ValueError("Choose a valid Publisher Signal bookmark backup.") from error
        with sqlite3.connect(self.path) as c:
            c.execute(CREATE)
            c.execute("BEGIN IMMEDIATE")
            if c.execute("SELECT count(*) FROM bookmarks").fetchone()[0]+len({row[0] for row in validated if not c.execute("SELECT 1 FROM bookmarks WHERE url=?",(row[0],)).fetchone()})>500:
                raise ValueError("The library can hold up to 500 links.")
            c.executemany("INSERT OR IGNORE INTO bookmarks VALUES (?,?,?,?,?,?,?,?)",validated)
            return c.total_changes
