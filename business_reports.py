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
        for m in re.finditer(r"\b(first|second|third|fourth)[ -]quarter(?: (?:of|fiscal))?\s+(20\d\d)\b",text,re.I):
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
    signal_segment=None
    reported_change=None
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
        # A multi-segment issuer may have opposite results across brands.
        # Prefer a clearly headed segment matching the target app brand;
        # otherwise refuse conflicting revenue directions rather than picking
        # whichever regex appears first. A segment is not app-level evidence.
        body_for_signal=re.sub(r"[*_]+","",body)
        app_brand=words(re.split(r"[:™®]|\s+[-–—|]\s+",app_name or "",maxsplit=1)[0])
        signal_segment=None
        if len(app_brand)>=5:
            headings=list(re.finditer(r"(?m)^\s{0,3}#{1,6}\s+([^\n]{3,100})\s*$",body))
            matching=[(i,m) for i,m in enumerate(headings)
                      if f" {app_brand} " in f" {words(m[1])} "
                      and len(words(m[1]).split())<=7
                      and not re.search(r"\b(?:2|ii|sequel|report(?:s|ed)?|earnings|results|guidance|quarter|highlights|financial|outlook|20\d{2})\b",words(m[1]),re.I)]
            if len(matching)==1:
                i,m=matching[0]
                section=body[m.end():headings[i+1].start() if i+1<len(headings) else len(body)]
                if re.search(r"advertising revenue|ad[- ]supported revenue|ad revenue|programmatic",section,re.I):
                    body_for_signal=re.sub(r"[*_]+","",section)
                    signal_segment=m[1].strip(" *#")
        if not signal_segment and len(app_brand)>=5:
            # SEC releases often encode headings as bold paragraphs, not
            # HTML h-tags. Accept one explicit segment-highlights heading
            # naming the exact app brand, and only its local narrative.
            plain=list(re.finditer(r"(?im)^\s*(?:##\s*)?([^\n]{5,120}?)\s+segment highlights\s*$",body))
            targets=[(i,m) for i,m in enumerate(plain) if f" {app_brand} " in f" {words(m[1])} "
                      and not re.search(r"\b(?:2|ii|sequel)\b",words(m[1]))]
            if len(targets)==1:
                i,m=targets[0]
                end=plain[i+1].start() if i+1<len(plain) else len(body)
                lines=body[m.end():end].splitlines()[:12]
                section="\n".join(lines)
                if re.search(r"advertising revenue|ad[- ]supported revenue|ad revenue|programmatic",section,re.I):
                    body_for_signal=re.sub(r"[*_]+","",section)
                    signal_segment=re.sub(r"^(?:(?:first|second|third|fourth)[ -]quarter\s+20\d{2}|Q[1-4]\s+20\d{2})\s+","",m[1].strip(),flags=re.I)
        pressure=bool(re.search(r"(?:declin\w+|lower|decreas\w+|fell|reduc\w+)\s+(?:in\s+)?(?:premium\s+)?programmatic\s+(?:ad(?:vertising)?\s+)?(?:volume|revenue|demand)",body_for_signal,re.I))
        # Reported digital results are more relevant than print or total
        # advertising for an app pitch; never combine digital and print.
        digital_down=bool(re.search(r"digital advertising revenues?\s+(?:of\s+\$[\d,.]+\s*(?:million|billion)\s+)?(?:decreased|declined|fell|was down)|lower\s+digital advertising revenues?",body_for_signal,re.I))
        digital_up=bool(re.search(r"digital advertising revenues?\s+(?:of\s+\$[\d,.]+\s*(?:million|billion)\s+)?(?:increased|grew|rose|was up)|higher\s+digital advertising revenues?",body_for_signal,re.I))
        if digital_down or digital_up:
            down,up=digital_down,digital_up
            if not signal_segment:signal_segment="digital advertising business"
        else:
            down=bool(re.search(r"(?:advertising|ad) revenues?\s+(?:of\s+\$[\d,.]+\s*(?:million|billion)\s+)?(?:decreased|declined|fell|was down)|lower\s+(?:digital\s+)?advertising revenues?",body_for_signal,re.I))
            up=bool(re.search(r"(?:advertising|ad(?:[- ]supported)?) revenues?\s*(?:of\s+\$[\d,.]+\s*(?:million|billion)\s+)?(?:increased|grew|rose|was up)|higher\s+(?:digital\s+)?advertising revenues?",body_for_signal,re.I))
        # Distinguish explicitly sequential quarterly changes from YoY.
        # A recovery can coexist with YoY decline; do not call it overall growth.
        seq_subject=r"\b(?:digital\s+)?(?:advertising|ad(?:[- ]supported)?) revenues?\b"
        seq_direction=r"(?P<verb>increased|grew|rose|was up|decreased|declined|fell|was down)"
        seq_values=set()
        for match in re.finditer(seq_subject+r"\s+(?:of\s+[$€£][\d,.]+\s*(?:million|billion)\s+)?"+seq_direction+r"\s+(?:by\s+)?(?P<num>\d{1,3}(?:\.\d{1,2})?)\s*(?:%|percent)\s+(?:quarter[- ]over[- ]quarter|sequentially|qoq|(?:compared (?:with|to)|versus|vs\.?)\s+(?:the\s+)?(?:prior|previous|preceding) quarter|(?:compared (?:with|to)|versus|vs\.?)\s+Q[1-4]\b)",body_for_signal[:2500],re.I):
            line=body_for_signal[max(0,body_for_signal.rfind("\n",0,match.start())):match.start()]
            if re.search(r"forecast|outlook|guidance|expect|nine months|year.to.date|six months",line,re.I):continue
            direction="increase" if match["verb"].lower() in {"increased","grew","rose","was up"} else "decrease"
            n=float(match["num"])
            if 0<n<=1000:seq_values.add((direction,n))
        if len(seq_values)==1 and re.fullmatch(r"Q[1-4] 20\d{2}",period[0]):
            direction,n=next(iter(seq_values))
            signal="advertising_growth" if direction=="increase" else "advertising_pressure"
            reported_change={"percent":n,"direction":direction,"basis":"quarter-over-quarter"}
        elif down and up:
            # Without an unambiguous comparable segment/period, this is not
            # a safe directional hook. Lifecycle may independently be useful.
            if lifecycle:
                signal="mature_game_lifecycle"
                signal_segment=None
            else:
                return None
        elif pressure:
            signal="programmatic_pressure"
        elif down:
            signal="advertising_pressure"
        elif up:
            signal="advertising_growth"
            if re.search(r"(?:nine months|year.to.date).{0,260}higher\s+(?:digital\s+)?advertising revenue",body_for_signal,re.I|re.S):
                signal_window="year-to-date"
            elif re.search(r"six months.{0,260}higher\s+(?:digital\s+)?advertising revenue",body_for_signal,re.I|re.S):
                signal_window="six-month period"
        elif re.search(r"\bcontinued strength in advertising\b|\bstrong (?:growth|performance) in advertising\b",body_for_signal,re.I):
            signal="advertising_priority"
        elif lifecycle:
            signal="mature_game_lifecycle"
            signal_segment=None
        else:
            return None
        # Only convey a number when it is explicitly the reported year-over-year
        # change in the same revenue category and unambiguous in the opening
        # results/highlights. Never infer percentages from tables or forecasts.
        if signal in ("advertising_growth","advertising_pressure") and not signal_window and not reported_change:
            subject=r"digital advertising revenues?" if (digital_down or digital_up) else r"(?:total )?(?:advertising|ad(?:[- ]supported)?) revenues?"
            direction=r"(?:increased|grew|rose|was up)" if signal=="advertising_growth" else r"(?:decreased|declined|fell|was down)"
            excerpt=body_for_signal[:2500]
            values=set()
            for match in re.finditer(r"(?i)\b"+subject+r"\s+(?:of\s+\$[\d,.]+\s*(?:million|billion)\s+)?"+direction+r"\s+(\d{1,3}(?:\.\d{1,2})?)\s*(?:%|percent)\s+year[- ]over[- ]year",excerpt):
                line=excerpt[max(0,excerpt.rfind("\n",0,match.start())):match.start()]
                if re.search(r"forecast|outlook|guidance|expect|nine months|year.to.date|six months",line,re.I):continue
                values.add(float(match[1]))
            if len(values)==1:
                n=next(iter(values))
                if 0<n<=1000:reported_change={"percent":n,"direction":"increase" if signal=="advertising_growth" else "decrease","basis":"year-over-year"}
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
            "business_report":True,"business_signal":signal,"signal_window":signal_window,"signal_segment":signal_segment,"reported_change":reported_change,"preview_relevant":relevant,"read_mode":row.get("read_mode","search preview"),
            "context_only":not verified,"_text":body}
