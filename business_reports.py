"""Bounded, issuer-matched earnings-report research; no scraping or retained corpus."""
import re
from datetime import date, timedelta
from urllib.parse import urlsplit

def words(value):
    return " ".join(re.findall(r"\w+",str(value).casefold()))

def issuer_aliases(name):
    base=words(name)
    if not base:
        return []
    alias=[base]
    # The app store often appends GROUP after the legal suffix.
    if re.search(r"\b(?:inc|incorporated|ltd|limited|corp|corporation|plc) group$",base):
        alias.append(base.rsplit(" ",1)[0])
    for a in list(alias):
        for x,y in (("inc","incorporated"),("corp","corporation"),("ltd","limited")):
            if re.search(rf"\b{x}$",a):
                alias.append(re.sub(rf"\b{x}$",y,a))
            if re.search(rf"\b{y}$",a):
                alias.append(re.sub(rf"\b{y}$",x,a))
    # Do not downgrade a generic brand to a single word.
    return list(dict.fromkeys(a for a in alias if len(a)>=5))

def report_queries(publisher, app, today=None):
    today=today or date.today()
    aliases=issuer_aliases(publisher)
    label=aliases[1] if len(aliases)>1 else (aliases[0] if aliases else publisher)
    # A second legal variant helps find SEC filings without hardcoded companies.
    expanded=next((a for a in aliases if a.endswith((" incorporated"," corporation"," limited"))),label)
    year=today.year
    return [f'"{label}" {year} quarterly earnings results advertising revenue programmatic',
            f'"{expanded}" {year} advertising revenue earnings report site:sec.gov',
            f'"{label}" investor relations quarterly results ad revenue',
            f'"{app}" publisher advertising strategy product launch media monetization']

def report_period(row, today=None):
    today=today or date.today()
    title=row.get("title","")
    # Report date is a period end when actual publication date is missing.
    m=re.search(r"\bQ([1-4])\s*[- /]?\s*(20\d\d)\b",title,re.I)
    if not m:
        # Some SEC fetchers replace informative titles with exhibit filenames.
        # Read only the report opening for its actual quarter, not comparison
        # periods located deep in financial tables.
        m=re.search(r"\bQ([1-4])\s*[- /]?\s*(20\d\d)\b",row.get("_text","")[:650],re.I)
    if not m:
        rev=re.search(r"\b(20\d\d)\s*[- /]?\s*Q([1-4])\b",title,re.I)
        if rev: q,y=int(rev[2]),int(rev[1])
        else:
            # Common SEC filer filename YYYYMMDD is an explicit report period.
            sec=re.search(r"\b(20\d\d)(0331|0630|0930|1231)\b",title)
            if not sec:return None
            y=int(sec[1]);q=("0331","0630","0930","1231").index(sec[2])+1
    else:q,y=int(m[1]),int(m[2])
    end=date(y,3*q,(31,30,30,31)[q-1])
    if end>today or today-end>timedelta(days=550):
        return None
    return f"Q{q} {y}",end.isoformat()

def issuer_source(row, publisher, official_sites=()):
    u=urlsplit(row.get("url","")); host=(u.hostname or "").casefold()
    aliases=issuer_aliases(publisher)
    if not aliases or u.scheme!="https":return False
    text=words(row.get("title","")+" "+row.get("_text",""))
    match=any(f" {a} " in f" {text} " for a in aliases)
    if not match:return False
    if host in ("sec.gov","www.sec.gov") and u.path.casefold().startswith("/archives/edgar/data/"):
        opening=words(row.get("title","")+" "+row.get("_text","")[:1800])
        return any(f" {a} " in f" {opening} " for a in aliases)
    if any(host==s or host.endswith("."+s) for s in official_sites):
        return True
    # Issuer-named investor-relations domain is a plausible first-party report
    # source. Require a distinctive two-word legal alias, not just a brand token.
    labels=re.split(r"\.",host)
    ir=host.startswith(("ir.","investor.","investors.","investorrelations."))
    return ir and any(len(a.split())>=2 and len(a.replace(" ",""))>=8 and
                      any(a.replace(" ","")==re.sub(r"[^a-z0-9]","",label) for label in labels)
                      for a in aliases)

def report_row(row,publisher,official_sites=(),verified=False,today=None):
    if not issuer_source(row,publisher,official_sites):
        return None
    period=report_period(row,today)
    if not period:return None
    title=row.get("title","")
    body=row.get("_text","")
    if not re.search(r"earnings|report|results|financial|10[- ]?q|press.?rele|\b20\d{6}\b",title+" "+body[:500],re.I):
        return None
    # A report must mention substantive ads activity, not just aggregate revenue.
    if not re.search(r"advertising revenue|programmatic|ad revenue|advertising demand",body,re.I):
        return None
    signal=None
    if verified:
        # Require direct issuer text, not a title or search-only snippet.
        if len(body.strip())<100:return None
        # The verified text must itself name the issuer, not just the preview title.
        normalized=words(body)
        if not any(f" {alias} " in f" {normalized} " for alias in issuer_aliases(publisher)):
            return None
        if re.search(r"(?:declin\w+|lower|decreas\w+|fell|reduc\w+)\s+(?:in\s+)?(?:premium\s+)?programmatic\s+(?:ad(?:vertising)?\s+)?(?:volume|revenue|demand)",body,re.I):
            signal="programmatic_pressure"
        elif re.search(r"(?:advertising|ad) revenue\s+(?:decreased|declined|fell|was down)|lower\s+(?:digital\s+)?advertising revenue",body,re.I):
            signal="advertising_pressure"
        elif re.search(r"(?:advertising|ad) revenue\s+(?:increased|grew|rose|was up)|higher\s+(?:digital\s+)?advertising revenue",body,re.I):
            signal="advertising_growth"
        else:
            return None
    return {"source":row["url"],"title":title,"date":row.get("date") or period[1],
            "period":period[0],"kind":"Issuer report: company-level advertising signal" if signal else "Issuer earnings-report lead",
            "scope":publisher,"exact_app":False,"monetization":False,"acquisition":False,
            "business_report":True,"business_signal":signal,"read_mode":row.get("read_mode","search preview"),
            "context_only":not verified,"_text":body}
