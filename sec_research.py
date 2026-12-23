"""Bounded, public SEC EDGAR data lane, independent of web-search quotas.

Only documented public files/APIs, exact issuer identity, and recent results.
No general crawling, credentials, or persistent filing content.
https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data
"""
import json
import re
import time
import threading
from datetime import date, timedelta
from html.parser import HTMLParser
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError, URLError
from business_reports import report_row, words

USER_AGENT = "Publisher Signal research (https://github.com/archanaov/publisher-signal)"
TICKERS="https://www.sec.gov/files/company_tickers.json"
HOSTS={"www.sec.gov","data.sec.gov"}
_MAX=4_000_000
_CACHE=None
_CACHE_AT=0
_BLOCK_UNTIL=0
_LAST_REQUEST=0
_REQUEST_LOCK=threading.Lock()

class SameHost(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        a,b=urlsplit(req.full_url),urlsplit(newurl)
        if b.scheme!="https" or b.hostname!=a.hostname:
            raise ValueError("Unexpected SEC redirect")
        return super().redirect_request(req,fp,code,msg,headers,newurl)

class FilingText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.text=[];self.skip=0;self.heading=False
    def handle_starttag(self,tag,attrs):
        if tag in {"script","style","noscript","ix:header","head"}:self.skip+=1
        if self.skip:return
        if tag in {"p","div","br","tr","li","section","h1","h2","h3","h4","h5","h6"}:self.text.append("\n")
        if tag in {"h1","h2","h3","h4","h5","h6"}:self.text.append("## ")
        if tag in {"td","th"}:self.text.append(" ")
    def handle_endtag(self,tag):
        if tag in {"script","style","noscript","ix:header","head"}:self.skip=max(self.skip-1,0);return
        if not self.skip and tag in {"p","div","tr","li","section","h1","h2","h3","h4","h5","h6"}:self.text.append("\n")
    def handle_data(self,data):
        if not self.skip:self.text.append(data.replace("\xa0"," "))
    def value(self):
        return "\n".join(" ".join(line.split()) for line in "".join(self.text).splitlines() if line.strip())

def issuer_key(s):
    s=words(s)
    s=re.sub(r"^the ","",s)
    s=re.sub(r" (?:incorporated|inc|corporation|corp|company|co|limited|ltd|plc|sa|llc)$","",s)
    return s

def legal_family(name):
    value=words(name)
    match=re.search(r"\b(incorporated|inc|corporation|corp|company|co|limited|ltd|plc|sa|llc)$",value)
    if not match:return ""
    return {"incorporated":"inc","corporation":"corp","company":"co","limited":"ltd"}.get(match[1],match[1])

def same_entity(a,b):
    return bool(issuer_key(a) and issuer_key(a)==issuer_key(b) and legal_family(a)==legal_family(b))

def resolve_issuer(index,name):
    key=issuer_key(name)
    length=len(key.replace(" ",""))
    legal=bool(re.search(r"\b(?:incorporated|inc|corporation|corp|company|co|limited|ltd|plc|sa|llc)$",words(name)))
    if length<5 or (length<7 and not legal):return None
    # Exact normalized legal entity, not fuzzy substring or parent inference.
    candidates={str(v["cik_str"]):v for v in index.values() if isinstance(v,dict) and
                v.get("cik_str") and same_entity(v.get("title",""),name)}
    return next(iter(candidates.values())) if len(candidates)==1 else None

def recent_results(data,today=None):
    today=today or date.today()
    r=data.get("filings",{}).get("recent",{})
    out=[]
    for i,form in enumerate(r.get("form",[])[:150]):
        try:
            d=date.fromisoformat(r["filingDate"][i])
            acc=r["accessionNumber"][i]
            f=r["primaryDocument"][i]
            items=r.get("items",[""]*150)[i]
        except (IndexError,KeyError,TypeError,ValueError):continue
        if not 0<=(today-d).days<=200:continue
        if not re.fullmatch(r"\d{10}-\d{2}-\d{6}",acc) or not re.fullmatch(r"[A-Za-z0-9_.-]+\.html?",f):continue
        if form=="8-K" and "2.02" in str(items) or form in ("10-Q","10-K","6-K"):
            out.append((d.isoformat(),acc,f,form))
    # Prefer actual results releases, then recent 10-Q as fallback.
    latest=max((date.fromisoformat(x[0]) for x in out),default=today)
    return sorted(out,key=lambda x:((latest-date.fromisoformat(x[0])).days<=7,x[3] in ("8-K","6-K"),x[0]),reverse=True)[:2]

def exhibit_names(directory,primary):
    candidates=[]
    for r in directory.get("directory",{}).get("item",[]):
        name=r.get("name","")
        if name==primary or not re.fullmatch(r"[A-Za-z0-9_.-]+\.html?",name,re.I):continue
        if re.search(r"press.?release|earnings|shareholder.?letter|ex(?:hibit)?[-_.]?99(?:[-_.]?1)?",name,re.I):
            candidates.append(name)
    return sorted(set(candidates),key=lambda n:(not bool(re.search(r"press.?release|earnings|shareholder.?letter",n,re.I)),n))[:2]

def subsidiary_exhibit(data,today=None):
    """Latest annual report only; the returned exhibit must prove ownership."""
    today=today or date.today()
    r=data.get("filings",{}).get("recent",{})
    eligible=[]
    for i,form in enumerate(r.get("form",[])[:150]):
        if form not in ("10-K","20-F"):continue
        try:d=date.fromisoformat(r["filingDate"][i]); acc=r["accessionNumber"][i]
        except (IndexError,KeyError,ValueError,TypeError):continue
        if 0<=(today-d).days<=730 and re.fullmatch(r"\d{10}-\d{2}-\d{6}",acc):
            eligible.append((d.isoformat(),acc))
    return max(eligible,default=None)

class SubsidiaryTable(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True);self.cells=[];self.cell=None
    def handle_starttag(self,tag,attrs):
        if tag in ("td","th"):self.cell=[]
    def handle_data(self,txt):
        if self.cell is not None:self.cell.append(txt)
    def handle_endtag(self,tag):
        if tag in ("td","th") and self.cell is not None:
            self.cells.append(" ".join(self.cell));self.cell=None

class SecDesk:
    def __init__(self,fetch=None):
        self.fetch=fetch or self._get
        self.calls=0;self.last=0.;self.blocked=False;self.errors=[];self.submissions={}
    def _get(self,url):
        global _BLOCK_UNTIL,_LAST_REQUEST
        if self.blocked or time.monotonic()<_BLOCK_UNTIL:raise RuntimeError("SEC cooldown active")
        p=urlsplit(url)
        if p.scheme!="https" or p.hostname not in HOSTS:raise ValueError("Not an official SEC endpoint")
        if self.calls>=7:raise RuntimeError("SEC request budget reached")
        with _REQUEST_LOCK:
            if time.monotonic()<_BLOCK_UNTIL:raise RuntimeError("SEC cooldown active")
            time.sleep(max(0,1.0-(time.monotonic()-_LAST_REQUEST)))
            _LAST_REQUEST=time.monotonic()
            self.calls+=1
        try:
            req=Request(url,headers={"User-Agent":USER_AGENT,"Accept":"application/json,text/html","Accept-Encoding":"identity"})
            with build_opener(SameHost()).open(req,timeout=12) as r:
                body=r.read(_MAX+1)
                if len(body)>_MAX:raise ValueError("SEC document exceeds read budget")
                return body
        except HTTPError as e:
            if e.code in (401,403,429):
                self.blocked=True
                try:delay=max(3600,float(e.headers.get("Retry-After","0")))
                except (ValueError,TypeError):delay=3600
                _BLOCK_UNTIL=time.monotonic()+delay
            raise RuntimeError(f"SEC HTTP {e.code}; not retried") from None
    def submission(self,cik):
        if cik not in self.submissions:
            self.submissions[cik]=json.loads(self.fetch("https://data.sec.gov/submissions/CIK"+cik.zfill(10)+".json"))
        return self.submissions[cik]
    def find_parent(self,child,candidate_cik):
        """An old exhibit is a hint, not evidence. Revalidate current annual exhibit."""
        if not re.fullmatch(r"\d{1,10}",str(candidate_cik or "")):return None
        cik=str(int(candidate_cik))
        try:
            data=self.submission(cik)
            parent=data.get("name","")
            if not parent or same_entity(parent,child):return None
            annual=subsidiary_exhibit(data)
            if not annual:return None
            filed,accession=annual
            path="https://www.sec.gov/Archives/edgar/data/"+cik+"/"+accession.replace("-","")+"/"
            directory=json.loads(self.fetch(path+"index.json"))
            names=[v.get("name","") for v in directory.get("directory",{}).get("item",[])]
            matches=[n for n in names if re.fullmatch(r"[A-Za-z0-9_.-]+\.html?",n,re.I)
                      and re.search(r"(?:^|[-_])(?:ex(?:hibit)?[-_.]?21(?:[-_.]?1)?|subsidiaries)(?:[_.-]|$)",n,re.I)]
            if len(matches)!=1:return None
            url=path+matches[0]
            html=self.fetch(url).decode("utf-8",errors="replace")
            table=SubsidiaryTable();table.feed(html)
            body=FilingText();body.feed(html);text=body.value()
            if not re.search(r"\bsubsidiaries\b",text,re.I) or not f" {words(parent)} " in f" {words(text)} ":return None
            # Some issuers publish a paragraph list, not a table. Require
            # a distinct exact line after the actual subsidiaries heading.
            sections=re.split(r"(?im)^\s*(?:##\s*)?(?:LIST OF )?SUBSIDIARIES\s*$",text,maxsplit=1)
            lines=sections[1].splitlines() if len(sections)==2 else []
            if not any(words(c)==words(child) for c in table.cells+lines):return None
            return {"name":parent,"source":url,"date":filed,"verified":True,"cik":cik}
        except (RuntimeError,URLError,TimeoutError,ValueError,TypeError,KeyError,OSError) as e:
            self.errors.append(str(e)[:160]);return None
    def find(self,name,app,parent=None):
        global _CACHE,_CACHE_AT
        if not name or str(name).casefold()=="unverified":return []
        try:
            if parent and parent.get("verified") and re.fullmatch(r"\d{1,10}",str(parent.get("cik",""))):
                cik=str(int(parent["cik"])); issuer=parent["name"]
            else:
                if self.fetch!=self._get: index=json.loads(self.fetch(TICKERS))
                else:
                    if _CACHE is None or time.monotonic()-_CACHE_AT>86400:
                        _CACHE=json.loads(self.fetch(TICKERS));_CACHE_AT=time.monotonic()
                    index=_CACHE
                matched=resolve_issuer(index,name)
                if not matched:return []
                cik=str(int(matched["cik_str"]));issuer=name
            # SEC submissions are the authoritative CIK metadata; never use guessed URLs.
            data=self.submission(cik)
            if not (parent and parent.get("verified")) and not same_entity(data.get("name",""),name):return []
            for filed,accession,primary,form in recent_results(data):
                path="https://www.sec.gov/Archives/edgar/data/"+cik+"/"+accession.replace("-","")+"/"
                if form in ("8-K","6-K"):
                    directory=json.loads(self.fetch(path+"index.json"))
                    files=exhibit_names(directory,primary)
                else: files=[primary]
                for file in files:
                    parser=FilingText()
                    parser.feed(self.fetch(path+file).decode("utf-8",errors="replace"))
                    body=parser.value()
                    # Original headline can establish the current quarter
                    # without picking a comparison quarter from body tables.
                    headline=next((line for line in body.splitlines()[:20] if len(line)<250 and
                                   re.search(r"quarter|earnings|financial results|shareholder",line,re.I)),file)
                    result=report_row({"url":path+file,"title":headline,"date":filed,"_text":body,"read_mode":"page text"},
                                      issuer,verified=True,expected_cik=cik,app_name=app)
                    if result:
                        if parent and parent.get("verified"):result["ownership_source"]=parent.get("source")
                        return [result]
        except (RuntimeError,URLError,TimeoutError,ValueError,TypeError,KeyError,OSError) as e:
            self.errors.append(str(e)[:160])
        return []
