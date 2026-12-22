"""Bounded, issuer-matched earnings-report research; no scraping or retained corpus."""
import re
from datetime import date, timedelta
from urllib.parse import urlsplit
EXCHANGE_HOSTS={"hkexnews.hk","www.hkexnews.hk","www1.hkexnews.hk","links.sgx.com","www.asx.com.au","asx.com.au"}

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
    if len(base.split())==1 and len(base)>=7:
        alias.extend([base+" inc",base+" incorporated"])
    return list(dict.fromkeys(a for a in alias if len(a)>=5))

def report_queries(publisher, app, today=None):
    today=today or date.today()
    aliases=issuer_aliases(publisher)
    label=aliases[1] if len(aliases)>1 else (aliases[0] if aliases else publisher)
    # A second legal variant helps find SEC filings without hardcoded companies.
    expanded=next((a for a in aliases if a.endswith((" incorporated"," corporation"," limited"))),label)
    year=today.year
    return [f'"{label}" {year} quarterly earnings shareholder letter advertising revenue programmatic',
            f'"{expanded}" {year} advertising revenue earnings report site:sec.gov',
            f'"{label}" investor relations quarterly results ad revenue',
            f'"{app}" {year} publisher advertising strategy ad-supported tier programmatic expansion',
            f'"{label}" {year} interim report half year results "{app}" site:hkexnews.hk']

def report_period(row, today=None):
    today=today or date.today()
    title=row.get("title","")
    opening=title+" "+row.get("_text","")[:3000]
    h=re.search(r"\b(?:six months|half year|half-year) ended (?:30 June|June 30,?)\s+(20\d\d)\b|\bH1\s*(20\d\d)\b|\b(20\d\d)\s+interim report\b",opening,re.I)
    if h:
        y=int(next(n for n in h.groups() if n))
        end=date(y,6,30)
        if 0<=(today-end).days<=550:return f"H1 {y}",end.isoformat()
        return None
    # Report date is a period end when actual publication date is missing.
    def quarters(text):
        found=[]
        for m in re.finditer(r"\bQ([1-4])\s*[- /]?\s*(?:FY\s*)?(20\d\d|\d{2})\b",text,re.I):
            found.append((int(m[1]),int(m[2])+(2000 if len(m[2])==2 else 0)))
        for m in re.finditer(r"\b(first|second|third|fourth) quarter(?: (?:of|fiscal))?\s+(20\d\d)\b",text,re.I):
            found.append((("first","second","third","fourth").index(m[1].lower())+1,int(m[2])))
        for m in re.finditer(r"\b(20\d\d)\s*[- /]?\s*Q([1-4])\b",text,re.I):
            found.append((int(m[2]),int(m[1])))
        return list(dict.fromkeys(found))
    explicit=quarters(title)
    m=explicit[0] if len(explicit)==1 else None
    if not m:
        # Tables commonly list the prior comparison quarter before the current
        # quarter. Use only explicitly observed completed periods, bounded by
        # the retrieval's publication date; don't promote a future forecast.
        body_periods=quarters(row.get("_text","")[:2400])
        try:published=date.fromisoformat(str(row.get("date") or "")[:10])
        except ValueError:published=None
        if published:
            observed=[(q,y) for q,y in body_periods if date(y,3*q,(31,30,30,31)[q-1])<=min(today,published)]
            if observed:m=max(observed,key=lambda v:(v[1],v[0]))
        elif len(body_periods)==1:
            m=body_periods[0]
    if not m:
        rev=re.search(r"\b(20\d\d)\s*[- /]?\s*Q([1-4])\b",title,re.I)
        if rev: q,y=int(rev[2]),int(rev[1])
        else:
            # Common SEC filer filename YYYYMMDD is an explicit report period.
            sec=re.search(r"(?<!\d)(20\d\d)(0331|0630|0930|1231)(?!\d)",title)
            if not sec:
                mdate=re.search(r"quarter ended\s+(March 31|June 30|September 30|December 31),?\s+(20\d\d)",title+" "+row.get("_text","")[:1200],re.I)
                if not mdate:return None
                y=int(mdate[2]);q=("march 31","june 30","september 30","december 31").index(mdate[1].lower())+1
            else:
                y=int(sec[1]);q=("0331","0630","0930","1231").index(sec[2])+1
    else:q,y=m
    end=date(y,3*q,(31,30,30,31)[q-1])
    if end>today or today-end>timedelta(days=550):
        return None
    return f"Q{q} {y}",end.isoformat()

def issuer_source(row, publisher, official_sites=(), expected_cik=None):
    u=urlsplit(row.get("url","")); host=(u.hostname or "").casefold()
    aliases=issuer_aliases(publisher)
    if not aliases or u.scheme!="https":return False
    if expected_cik and host in ("sec.gov","www.sec.gov"):
        cik=re.match(r"/archives/edgar/data/(\d+)/",u.path,re.I)
        if cik and int(cik[1])==int(expected_cik):return True
    text=words(row.get("title","")+" "+row.get("_text",""))
    match=any(f" {a} " in f" {text} " for a in aliases)
    if not match:return False
    if host in EXCHANGE_HOSTS or (host in ("sec.gov","www.sec.gov") and u.path.casefold().startswith("/archives/edgar/data/")):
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

def report_row(row,publisher,official_sites=(),verified=False,today=None,expected_cik=None,app_name=None):
    if not issuer_source(row,publisher,official_sites,expected_cik):
        return None
    period=report_period(row,today)
    if not period:return None
    title=row.get("title","")
    body=row.get("_text","")
    if not re.search(r"earnings|report|results|financial|shareholder|10[- ]?q|6[- x]?k|press.?rele|\b20\d{6}\b",title+" "+body[:1500],re.I):
        return None
    # A game-specific commercial lifecycle signal is useful even if a
    # shareholder report does not break out ad revenue. Require an exact
    # named game (not a sequel/subtitle) in the same passage.
    lifecycle=False
    if app_name:
        app=app_name.split(":")[0].strip()
        if len(words(app))>=6:
            # Do not match a prefixed title such as "Game: sequel".
            pattern=r"(?<!\w)"+re.escape(app)+r"(?!\w)(?=\s*(?:\(|[,.;]|has\b|have\b|was\b|is\b|launched\b))"
            for sentence in re.split(r"(?<=[.!?。])\s+|\n\s*\n",body):
                if not re.search(pattern,sentence,re.I):continue
                if re.search(r"\b(?:based on|adapted from)\b.{0,90}"+re.escape(app)+r"\s*\(",sentence,re.I):continue
                if re.search(r"long[- ]term (?:operat\w*|performance|stability)|stable (?:long[- ]term|performance|operat\w*)|maintain\w* (?:robust|steady|stable)|long[- ]running (?:game|title)|sustain\w* (?:long[- ]term|operat\w*)",sentence,re.I):
                    lifecycle=True;break
    # Ad costs are user acquisition spend, not publisher ad revenue.
    relevant=bool(lifecycle or re.search(r"advertising revenue|programmatic|ad[- ]supported revenue|ad revenue|advertising demand|strength in advertising|advertising\s*\|",body,re.I))
    # A verified official recent report is worth opening even if search only
    # returned its cover/table. Verify relevance in the actual retrieved text.
    if verified and not relevant:return None
    signal=None
    signal_window=None
    if verified:
        # Require direct issuer text, not a title or search-only snippet.
        if len(body.strip())<100:return None
        # The verified text must itself name the issuer, not just the preview title.
        normalized=words(body)
        reg=urlsplit(row["url"])
        cik=re.match(r"/archives/edgar/data/(\d+)/",reg.path,re.I)
        same_issuer=bool(expected_cik and reg.hostname in {"www.sec.gov","sec.gov"} and cik and int(cik[1])==int(expected_cik))
        if not same_issuer and not any(f" {alias} " in f" {normalized} " for alias in issuer_aliases(publisher)):
            return None
        body_for_signal=re.sub(r"[*_]+","",body)
        if re.search(r"(?:declin\w+|lower|decreas\w+|fell|reduc\w+)\s+(?:in\s+)?(?:premium\s+)?programmatic\s+(?:ad(?:vertising)?\s+)?(?:volume|revenue|demand)",body_for_signal,re.I):
            signal="programmatic_pressure"
        elif re.search(r"(?:advertising|ad) revenue\s+(?:decreased|declined|fell|was down)|lower\s+(?:digital\s+)?advertising revenue",body_for_signal,re.I):
            signal="advertising_pressure"
        elif re.search(r"(?:advertising|ad(?:[- ]supported)?) revenue\s*(?:increased|grew|rose|was up)|higher\s+(?:digital\s+)?advertising revenue",body_for_signal,re.I):
            signal="advertising_growth"
            if re.search(r"(?:nine months|year.to.date).{0,260}higher\s+(?:digital\s+)?advertising revenue",body_for_signal,re.I|re.S):
                signal_window="year-to-date"
            elif re.search(r"six months.{0,260}higher\s+(?:digital\s+)?advertising revenue",body_for_signal,re.I|re.S):
                signal_window="six-month period"
        elif re.search(r"\bcontinued strength in advertising\b|\bstrong (?:growth|performance) in advertising\b",body,re.I):
            signal="advertising_priority"
        elif lifecycle:
            signal="mature_game_lifecycle"
        else:
            return None
    display_date=row.get("date") or period[1]
    u=urlsplit(row["url"])
    if u.hostname in EXCHANGE_HOSTS:
        # HKEX disclosure filenames encode exchange release date.
        filed=re.search(r"/(20\d{2})/(\d{2})(\d{2})/\1\2\3\d+\.pdf$",u.path,re.I)
        if filed:
            try:display_date=date(int(filed[1]),int(filed[2]),int(filed[3])).isoformat()
            except ValueError:pass
    kind=("Issuer report: exact game lifecycle context" if signal=="mature_game_lifecycle" else
          "Issuer report: company-level advertising signal" if signal else "Issuer earnings-report lead")
    if title.strip().isdigit() or title.strip() in {"sec.gov","hkexnews.hk"}:
        title=f"{publisher} {period[0]} issuer report"
    return {"source":row["url"],"title":title,"date":display_date,
            "period":period[0],"kind":kind,
            "scope":publisher,"exact_app":bool(signal=="mature_game_lifecycle"),"report_app":app_name if signal=="mature_game_lifecycle" else None,"monetization":False,"acquisition":False,
            "business_report":True,"business_signal":signal,"signal_window":signal_window,"preview_relevant":relevant,"read_mode":row.get("read_mode","search preview"),
            "context_only":not verified,"_text":body}
