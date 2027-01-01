"""Independent ownership proof and recent ad-relevant publisher news."""
import re
from datetime import date,timedelta
from urllib.parse import urlsplit
from business_reports import words,issuer_aliases

def sec_source(url):
    u=urlsplit(url)
    return u.scheme=="https" and u.hostname in {"sec.gov","www.sec.gov"} and u.path.lower().startswith("/archives/edgar/data/")

def valid_recent(row,today=None,max_days=730):
    today=today or date.today()
    try:d=date.fromisoformat(str(row.get("date") or "")[:10])
    except ValueError:return False
    return 0<=(today-d).days<=max_days

def ownership_candidate(row,child,sites=(),today=None):
    url=row.get("url",""); host=urlsplit(url).hostname or ""
    if not (sec_source(url) or any(host==s or host.endswith("."+s) for s in sites)):
        return None
    if row.get("date") and not valid_recent(row,today):return None
    body=row.get("_text","")
    # Exact subsidiary name and explicit ownership phrasing are required;
    # a shared brand token, partnership or advertiser relationship is not proof.
    if not f" {words(child)} " in f" {words(body)} ":return None
    m=re.search(r"list of subsidiaries of\s+([A-Za-z0-9&.,'() -]{3,100}?)\s+as of\s+([A-Za-z]+\s+\d{1,2},?\s+20\d{2})",body,re.I)
    own_exhibit=bool(m)
    if m:
        parent=m[1].strip(" ,.")
        # Match the child as a distinct row or line after the exhibit header.
        if not re.search(r"(?:\||\n)\s*"+re.escape(child)+r"\s*(?:\||\n|$)",body[m.end():],re.I):
            return None
        from datetime import datetime
        try:asof=datetime.strptime(m[2].replace(",",""),"%B %d %Y").date()
        except ValueError:return None
        if not 0<=((today or date.today())-asof).days<=730:return None
    elif sec_source(url) and re.search(r"\bexhibit\s+21(?:\.\d+)?\b",body[:1200],re.I):
        # Many official Exhibit 21 lists have an issuer heading followed by
        # SUBSIDIARIES, without the phrase "list of subsidiaries of ... as of".
        # Require a distinct exact legal-company row and a dated official exhibit.
        heading=re.search(r"(?im)^\s*[*# ]*([A-Z][A-Z0-9 &.,'()\-]{4,100}?)\s*[*# ]*\n(?:\s*\n)*\s*[*# ]*(?:LIST OF )?SUBSIDIARIES\b",body[:3000])
        if not heading or not re.search(r"(?im)^\s*(?:[|*]\s*)?"+re.escape(child)+r"\s*(?:[|*]|$)",body[heading.end():]):
            return None
        parent=heading[1].strip(" ,.")
        stamp=re.search(r"(?<!\d)(20\d{2})(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])(?!\d)",urlsplit(url).path)
        if stamp:
            try:asof=date(*map(int,stamp.groups()))
            except ValueError:return None
            if not 0<=((today or date.today())-asof).days<=730:return None
        elif not valid_recent(row,today):return None
        own_exhibit=True
    else:
        suffix=r"(?:Inc\.?|Incorporated|Ltd\.?|Limited|Corporation|Corp\.?|PLC|S\.A\.?|GmbH|AB|LLC|AG|N\.V\.?)"
        p=re.compile(re.escape(child)+r"\s*(?:,\s*)?(?:is\s+)?(?:a\s+)?(?:direct\s+|indirect\s+)?(?:wholly[- ]owned\s+)?subsidiary of\s+([A-Za-z0-9&.' -]{2,85}?\s+"+suffix+r")(?=[\s,.;:)]|$)",re.I)
        m=p.search(body)
        if not m or not valid_recent(row,today):return None
        parent=m[1].strip(" ,.")
    if words(parent)==words(child) or len(words(parent))<5:return None
    cik=re.search(r"/Archives/edgar/data/(\d+)/",url,re.I)
    return {"name":parent,"source":url,"date":row.get("date"),"verified":row.get("read_mode") in ("page text","article extract"),
            "cik":cik[1] if cik and own_exhibit else None}

def ownership_lead(row,child,sites=()):
    """Candidate only: search previews may omit the exact exhibit heading/date.
    All claims still require ownership_candidate on the retrieved full text.
    """
    if ownership_candidate(row,child,sites):return True
    url=row.get("url","")
    if not sec_source(url):return False
    title=row.get("title","")
    # Official subsidiary exhibit discovered from a child-scoped query.
    descriptor=title+" "+urlsplit(url).path.rsplit("/",1)[-1]
    if not re.search(r"subsidiar(?:y|ies)|ex(?:hibit)?[-_. ]?21(?:[._-]?1)?",descriptor,re.I):return False
    return f" {words(child)} " in f" {words(row.get('_text','')+' '+title)} "

NEWS_HOSTS={"adexchanger.com","digiday.com","mobilegamer.biz","pocketgamer.biz","gamesindustry.biz","venturebeat.com","mobidictum.com","gamesforum.com","adweek.com","pressgazette.co.uk"}
PARTNER_HOSTS={"google.com","googleblog.com","unity.com","applovin.com","digitalturbine.com","liftoff.ai","bidmachine.com","inmobi.com","mintegral.com","appodeal.com","pubmatic.com","moloco.com","verve.com","ogury.com","anymindgroup.com","nimbus.com","indexexchange.com","adform.com","chartboost.com","aditude.com"}
def host_matches(host,domains):
    return any(host==d or host.endswith("."+d) for d in domains)

def news_row(row,publisher,app,sites=(),verified=False,today=None,support_links=()):
    target=urlsplit(row.get("url",""))
    host=target.hostname or ""
    # A store-linked support portal grants only its exact non-root path,
    # not every unrelated customer of a shared helpdesk provider.
    support_bound=any(link.get("role")=="support" and (u:=urlsplit(link.get("url",""))).scheme=="https" and u.hostname==host and
                      len(u.path.strip("/"))>=5 and (target.path.rstrip("/")==u.path.rstrip("/") or target.path.startswith(u.path.rstrip("/")+"/"))
                      for link in support_links)
    if not (host_matches(host,set(sites)|NEWS_HOSTS|PARTNER_HOSTS) or support_bound):return None
    if not valid_recent(row,today,550):return None
    shortapp=app.split(":")[0].strip()
    title=words(row.get("title",""))
    body=row.get("_text","")
    aliases=issuer_aliases(publisher)+([words(shortapp)] if len(words(shortapp))>=5 else [])
    if not any(f" {a} " in f" {title} " for a in aliases):return None
    if verified and not any(f" {a} " in f" {words(body)} " for a in aliases):return None
    # Only bounded, concrete monetization developments. Generic funding/news
    # cannot supply an ad-specific claim.
    patterns=[
       ("ad_supported_launch",r"\b(?:launch(?:ed|es|ing)?|introduc(?:ed|es|ing)|roll(?:ed|s|ing)? out|expand(?:ed|s|ing)?)\b.{0,90}\b(?:ad[- ]supported (?:tier|plan|service|version)|advertising[- ]supported (?:tier|plan|service))\b"),
       ("programmatic_expansion",r"\b(?:launch(?:ed|es|ing)?|expand(?:ed|s|ing)?|introduc(?:ed|es|ing)|open(?:ed|s|ing)?)\b.{0,100}\b(?:programmatic (?:advertising|demand|buying|ad sales|inventory)|biddable ad sales)\b"),
       ("new_ad_format",r"\b(?:launch(?:ed|es|ing)?|introduc(?:ed|es|ing)|roll(?:ed|s|ing)? out)\b.{0,100}\b(?:rewarded video ads?|rewarded ads?|video ad (?:format|placement)s?|native ads?|interstitial ads?)\b"),
    ]
    signal=next((k for k,p in patterns if re.search(p,body,re.I|re.S)),None)
    # Explicit updated ad-free benefits are relevant even when the release
    # does not announce a new ad format. Only publisher-controlled sources
    # with exact app identity and dated concrete product changes qualify.
    app_words=words(shortapp)
    exact_app=bool(len(app_words)>=5 and f" {app_words} " in f" {words(body)} ")
    if not signal and exact_app and (host_matches(host,set(sites)) or support_bound):
        change=r"\b(?:updated|upgraded|improved|revamped|reworked|changed|introduced|launched|revised|added)\b"
        adpass=r"\b(?:ad[- ]removal (?:pass|benefits?|package|product)|ad[- ]free (?:pass|membership|subscription|plan)|remove ads (?:\d+[- ]day )?pass|permanent (?:ads?|advertisements?) skip|skip (?:all |the )?(?:ads|advertisements))\b"
        matches=list(re.finditer(change+r"[^.!?]{0,150}"+adpass+r"|"+adpass+r"[^.!?]{0,150}"+change,body,re.I|re.S))
        if matches:
            pending=bool(re.search(r"\b(?:will be|will|plan to|plans to|planned|upcoming|may|could)\b[^.!?]{0,100}"+change,body,re.I))
            signal="ad_free_benefit_announcement" if pending else "ad_free_benefit_update"
    if not signal:return None
    return {"source":row["url"],"title":row["title"],"date":row["date"],"kind":"Recent ad-monetization news" if verified else "Ad-monetization news lead",
            "scope":publisher,"exact_app":len(words(shortapp))>=5 and f" {words(shortapp)} " in f" {words(body)} ",
            "monetization":False,"acquisition":False,"news_signal":signal if verified else None,
            "news_lead":True,"context_only":not verified,"read_mode":row.get("read_mode"),"_text":body}
