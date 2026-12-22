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

NEWS_HOSTS={"adexchanger.com","digiday.com","mobilegamer.biz","pocketgamer.biz","gamesindustry.biz","venturebeat.com","mobidictum.com","gamesforum.com","adweek.com","pressgazette.co.uk"}
PARTNER_HOSTS={"google.com","googleblog.com","unity.com","applovin.com","digitalturbine.com","bidmachine.com","inmobi.com","mintegral.com","appodeal.com","pubmatic.com","moloco.com","verve.com","ogury.com","anymindgroup.com","nimbus.com","indexexchange.com","adform.com","chartboost.com"}
def host_matches(host,domains):
    return any(host==d or host.endswith("."+d) for d in domains)

def news_row(row,publisher,app,sites=(),verified=False,today=None):
    host=urlsplit(row.get("url","")).hostname or ""
    if not host_matches(host,set(sites)|NEWS_HOSTS|PARTNER_HOSTS):return None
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
    if not signal:return None
    return {"source":row["url"],"title":row["title"],"date":row["date"],"kind":"Recent ad-monetization news" if verified else "Ad-monetization news lead",
            "scope":publisher,"exact_app":len(words(shortapp))>=5 and f" {words(shortapp)} " in f" {words(body)} ",
            "monetization":False,"acquisition":False,"news_signal":signal if verified else None,
            "news_lead":True,"context_only":not verified,"read_mode":row.get("read_mode"),"_text":body}
