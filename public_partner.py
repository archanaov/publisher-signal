"""Small independent scan of explicitly reviewed official partner case hubs.
Only same-host HTTPS articles, robots and noai/noarchive respected. No
general search provider retry or rate-limit bypass. No storing article bodies.
"""
from urllib.parse import urljoin, urlsplit
from html.parser import HTMLParser
from datetime import date, datetime
import re,time,hashlib
from urllib.error import URLError
from public_google import GooglePublic, Page, alias, norm, short_lead_match, verify_case_identity, key_match, linked_app_outcome

HUBS=(
    ("https://unity.com/solutions/app-monetization", "/resources/", "Unity"),
    ("https://www.moloco.com/customers", "/case-studies/", "Moloco"),
    ("https://verve.com/case-studies/", "/case-studies/", "Verve"),
    ("https://pubmatic.com/case-studies/", "/case-studies/", "PubMatic"),
    ("https://appodeal.com/success-stories/", "/success-stories/", "Appodeal"),
)
HOSTS={urlsplit(url).hostname for url,_,_ in HUBS}

class HubLinks(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links=[];self.href=None;self.text=[]
    def handle_starttag(self,tag,attrs):
        if tag=="a":
            self.href=dict(attrs).get("href");self.text=[]
    def handle_data(self,data):
        if self.href:self.text.append(data)
    def handle_endtag(self,tag):
        if tag=="a" and self.href:
            self.links.append((self.href," ".join(self.text)))
            self.href=None;self.text=[]

class PartnerPublic(GooglePublic):
    hosts=HOSTS
    timeout=3
    _network_backoff={}
    def cases(self,identity,partner_hints=()):
        # A matching public/SDK source is a routing hint, never proof of a
        # current integration. The remaining reviewed hubs receive a stable
        # rotating priority across app IDs and days, not a perpetual Unity-first
        # queue. No extra requests or rate-limit retries.
        routing_key=str(identity.get("store_id") or identity.get("app") or "")+"|"+date.today().isoformat()
        hints={str(h).strip().lower().removeprefix("www.") for h in partner_hints}
        def priority(row):
            host=urlsplit(row[0]).hostname.removeprefix("www.")
            vendor=row[2].lower()
            # Unity's reviewed hub is specifically mobile monetization, including
            # hybrid games and apps. Preserve that strong default when store
            # metadata shows both ads and purchases and no better hint exists.
            # Other reviewed hubs rotate rather than being permanently last.
            relevance=0 if host in hints or vendor in hints else 1 if identity.get("ads_disclosed") and identity.get("iap_disclosed") and vendor=="unity" else 2
            return (relevance,hashlib.sha256((routing_key+"|"+host).encode()).hexdigest())
        hubs=sorted(HUBS,key=priority)
        app=alias(identity.get("app","")); pub=alias(identity.get("publisher",""))
        # Generic legal-name lead: vendor case titles often use the studio's
        # short brand (e.g. "Studio Games Oy" -> "Studio"), not its store
        # display name. Only a lead until the read article corroborates
        # the exact app AND operating publisher; never guess case URLs.
        words=pub.split()
        stripped=" ".join(w for w in words if w not in {"games","gaming","studio","studios","oy","inc","ltd","llc","limited","gmbh","ab","corp","co"})
        stem=words[0] if len(words)>1 and len(words[0])>=6 and words[0] not in {"mobile","digital","global","gaming","studio","games","media","software","technology","interactive","entertainment"} else ""
        names=list(dict.fromkeys(n for n in [app,pub," ".join(words[:2])] if len(n)>=5 or (n==app and len(n)>=3)))
        unity_names=list(dict.fromkeys(names+[x for x in (stripped,stem) if len(x)>=6]))
        if not names:return []
        found=[];attempts=0;started=time.monotonic()
        for hub,prefix,partner in hubs:
            if self.calls>=8 or attempts>=2 or time.monotonic()-started>=12:break
            host=urlsplit(hub).hostname
            leads=unity_names if partner=="Unity" else names
            if not self.fetch and time.monotonic()<self._network_backoff.get(host,0):
                self.errors.append(f"{partner}: network cooldown active")
                continue
            try:
                raw=self.read(hub,1500000).decode("utf8","replace")
                policy=Page();policy.feed(raw)
                if policy.restrictions():continue
                parser=HubLinks();parser.feed(raw)
                candidates=[]
                for href,label in parser.links:
                    u=urljoin(hub,href); p=urlsplit(u)
                    if p.scheme!="https" or p.hostname!=urlsplit(hub).hostname or p.username or p.password or p.port not in (None,443) or p.query or p.fragment:continue
                    if not p.path.startswith(prefix) or p.path.rstrip("/")==prefix.rstrip("/"):continue
                    if partner=="Unity" and not re.fullmatch(r"/resources/[a-zA-Z0-9-]+/?",p.path):continue
                    if any(short_lead_match(n,p.path.replace("-"," ")+" "+label) for n in leads):candidates.append(u)
                candidates=list(dict.fromkeys(candidates))
                candidates.sort(key=lambda u:(not short_lead_match(app,urlsplit(u).path.replace("-"," ")),u))
                for url in candidates[:2-attempts]:
                    if self.calls>=9 or time.monotonic()-started>=12:break
                    attempts+=1
                    page=Page();page.feed(self.read(url,1500000).decode("utf8","replace"))
                    if page.restrictions():continue
                    body=" ".join(page.main);title=" ".join(page.title).strip()
                    linked_outcome=linked_app_outcome(identity,page.main_with_links())
                    named_scope=verify_case_identity(app,pub,leads,title,body,identity)
                    if len(body)<300 or not (named_scope or linked_outcome):continue
                    if partner=="Unity" and not linked_outcome:
                        # A publisher-only slug is merely a navigation lead.
                        # Require the exact app in the article and either
                        # title app match or publisher title + publisher body.
                        # The first token alone is never publishing proof.
                        publisher_proof=next((x for x in (pub," ".join(words[:2])) if len(x)>=7 and key_match(x,body)),"")
                        if not key_match(app,body) or not (key_match(app,title) or (publisher_proof and any(key_match(n,title) for n in (pub,stripped,stem) if n))):continue
                        if re.search(r"\b(?:roundup|success stories|case studies|top studios)\b",title,re.I):continue
                    if re.search(r"\b"+re.escape(app)+r"\s+(?:2|ii|sequel)\b",norm(title)):continue
                    if not (re.search(r"\b(?:ad revenue|ad yield|eCPM|ARPDAU|fill rate|ad earnings|ad monetization|ad monetisation)\b",body,re.I)
                           and re.search(r"\b(?:mediation|bidding|rewarded|interstitials?|native ads?|app.open|ad placements?|waterfall|banners?|MREC)\b",body,re.I)):continue
                    stamp=page.meta.get("article:published_time","")[:10]
                    try:stamp=date.fromisoformat(stamp).isoformat() if stamp else ""
                    except ValueError:stamp=""
                    if not stamp:
                        # Unity displays a dateline in the article itself.
                        # Only accept an early standalone visible dateline.
                        for line in body[:3000].splitlines():
                            match=re.fullmatch(r"\s*([A-Z][a-z]{2,8} \d{1,2}, \d{4})(?:\s*\|.*)?\s*",line)
                            if match:
                                for fmt in ("%b %d, %Y","%B %d, %Y"):
                                    try:stamp=datetime.strptime(match[1],fmt).date().isoformat();break
                                    except ValueError:pass
                                if stamp:break
                    found.append({"source":url,"title":title,"scope":identity["app"],"exact_app":True,"date":stamp,
                        "kind":f"Historical {partner} publisher case","partner_case":True,"monetization":True,
                        "acquisition":False,"context_only":False,"read_mode":"page text","linked_app_outcome":linked_outcome,"outcome_only_scope":bool(linked_outcome and (not named_scope or not short_lead_match(app,title))),"_text":body[:65000]})
                    break
            except (RuntimeError,ValueError,TypeError,OSError) as err:
                if not self.fetch and (isinstance(err,(TimeoutError,URLError)) or "timed out" in str(err).lower()):
                    self._network_backoff[host]=time.monotonic()+900
                self.errors.append(f"{partner}: {str(err)[:120]}")
        return found
