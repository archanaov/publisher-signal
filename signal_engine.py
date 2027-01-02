"""Standalone Publisher Signal. Anonymous company-level evidence only."""
import json
import re
from multi_case_scope import multi_scope
import time
from datetime import date
from email.utils import parsedate_to_datetime
import threading
from pitch import ranked_suggest, clean, implemented_format_evidence
from case_actions import scoped_revenue_route, anonymous_or_cross_channel_case, board_game_store_alias, app_channel_scope, action_candidates, publisher_title_collision, portfolio_metric_scope, footnote_banner_scope, explicit_shared_brand_portfolio, controlled_nonpayer_rollout, sdk_performance_migration, controlled_predicted_segmentation
from opportunity_reasoning import historical_supplier_constraint
from appgoblin import signals
from store_disclosure import store_badges, merge_ad_disclosure
from store_review_reasoning import review_evidence, merge_review_evidence
from apple_lookup import lookup as apple_lookup, identity as apple_identity
from website_research import store_links, merge_links, navigation, product_facts, match_seed, lifecycle_notice
from source_catalog import catalog_matches
from business_reports import report_queries, report_row
from sec_research import SecDesk
from public_google import GooglePublic, linked_app_outcome, linked_case_lead
from public_partner import PartnerPublic
from publisher_context import ownership_candidate,ownership_lead,news_row,host_matches,PARTNER_HOSTS
from urllib.parse import parse_qs, urlsplit, urlunsplit
from ipaddress import ip_address
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

ENDPOINT = "https://mcp.parallel.ai/mcp?tools=web_search,web_fetch"
PROTOCOL = "2025-03-26"
RESEARCH_CALLS = 5
DEEP_RESEARCH_CALLS = 8
ARTICLE_URLS = 3
EXTENDED_RESEARCH_CALLS = 15
EXTENDED_ARTICLE_LIMIT = 12
MAX_RESPONSE = 1_500_000
PACKAGE = re.compile(r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+")
APP_ID = re.compile(r"[0-9]{5,15}")

def normalize(value):
    value = value.strip()
    if not value or len(value) > 250 or any(ord(c) < 32 for c in value):
        raise ValueError("Enter a store link, bundle ID, or public company name.")
    if re.fullmatch(r"(?i)id[0-9]{5,15}",value):
        return value[2:]
    if value.lower().startswith("ios:"):
        body=value[4:].strip()
        if APP_ID.fullmatch(body):return body
        if PACKAGE.fullmatch(body):return "ios:"+body
        raise ValueError("Enter an exact iOS bundle ID or numeric App Store ID.")
    if re.fullmatch(r"[0-9]+(?:\.[0-9]+)?[eE][+-]?[0-9]+",value):
        raise ValueError("Use the exact App Store ID, not a rounded spreadsheet number.")
    if value.startswith(("http:", "https:")):
        url = urlsplit(value)
        if url.scheme != "https" or url.netloc not in {"play.google.com", "apps.apple.com", "itunes.apple.com"}:
            raise ValueError("Use an official HTTPS Google Play or App Store listing.")
        if url.netloc == "play.google.com" and url.path == "/store/apps/details":
            ids = parse_qs(url.query).get("id", [])
            if len(ids) == 1 and PACKAGE.fullmatch(ids[0]):
                return ids[0]
        if url.netloc in {"apps.apple.com", "itunes.apple.com"} and "/app/" in url.path:
            match = re.search(r"/id([0-9]{5,15})/?$", url.path)
            if match:
                return match.group(1)
        raise ValueError("The store link does not contain a valid app ID.")
    if PACKAGE.fullmatch(value) or APP_ID.fullmatch(value):
        return value
    if not re.fullmatch(r"[\w .&'’()_-]{2,100}", value):
        raise ValueError("Only a public company name or an official store ID is supported.")
    return value

class Search:
    # One anonymous provider is shared by all app analyses in this process.
    # Creating a fresh Desk must not create a fresh quota or ignore a 429.
    _state_lock=threading.Lock()
    _paused_until=0.0
    _paused_status=None
    def __init__(self):
        self.session = None
        self.index = 0
        self.rate_limited = False
        self.retry_after = None
        self.blocked_status = None
        self.max_rpc = None
        self.budget_exhausted = False
        self._check_shared()

    def _check_shared(self):
        with Search._state_lock:
            remaining=Search._paused_until-time.monotonic()
            status=Search._paused_status
        if remaining>0 and status:
            self.blocked_status=status
            self.rate_limited=status==429
            self.retry_after=str(int(remaining)+1)
            return True
        return False

    def _pause_shared(self,status,retry_after=None):
        delay=14400.0
        if retry_after:
            try:
                delay=max(delay,float(retry_after))
            except (TypeError,ValueError):
                try:delay=max(delay,parsedate_to_datetime(retry_after).timestamp()-time.time())
                except (TypeError,ValueError,OverflowError):pass
        with Search._state_lock:
            until=time.monotonic()+delay
            if until>=Search._paused_until:
                Search._paused_until=until
                Search._paused_status=status
        self.blocked_status=status
        self.rate_limited=status==429
        self.retry_after=str(int(delay))

    def provider_failure(self,message):
        status=re.search(r"(?i)\b(?:HTTP(?: status)?|status(?: code)?)\s*[:=]?\s*(401|402|403|429)\b",message)
        if status:
            self.blocked_status=int(status[1])
        elif re.search(r"(?i)rate.limit|too many requests|quota exceeded",message):
            self.blocked_status=429
        if self.blocked_status:
            self._pause_shared(self.blocked_status)
        return message

    def rpc(self, method, params, notification=False):
        self._check_shared()
        if self.rate_limited: raise RuntimeError("Search rate limit reached; no further requests.")
        if self.blocked_status: raise RuntimeError(f"Search provider returned HTTP {self.blocked_status}; no further requests.")
        if self.max_rpc is not None and self.index>=self.max_rpc:
            self.budget_exhausted=True
            raise RuntimeError("Research request budget reached; retaining earlier evidence.")
        self.index += 1
        body = {"jsonrpc":"2.0","method":method,"params":params}
        if not notification:
            body["id"] = self.index
        headers = {"Accept":"application/json, text/event-stream","Content-Type":"application/json","MCP-Protocol-Version":PROTOCOL}
        if self.session:
            headers["Mcp-Session-Id"] = self.session
        request = Request(ENDPOINT, data=json.dumps(body).encode(), headers=headers, method="POST")
        try:
            with urlopen(request, timeout=24) as response:
                self.session = response.headers.get("mcp-session-id") or self.session
                if notification: return None
                if response.headers.get_content_type() == "text/event-stream":
                    remaining = MAX_RESPONSE
                    deadline = time.monotonic() + 35
                    while remaining > 0 and time.monotonic() < deadline:
                        raw = response.readline(remaining + 1)
                        if not raw or len(raw) > remaining:
                            raise RuntimeError("Search response was empty or exceeded the read budget.")
                        remaining -= len(raw)
                        if raw.startswith(b"data:"):
                            msg = json.loads(raw[5:])
                            if msg.get("id") == self.index:
                                break
                    else:
                        raise RuntimeError("Search returned no matching response.")
                else:
                    raw = response.read(MAX_RESPONSE + 1)
                    if len(raw) > MAX_RESPONSE:
                        raise RuntimeError("Search response exceeded the read budget.")
                    msg = json.loads(raw)
        except HTTPError as e:
            if e.code in {401,402,403,429}:
                self._pause_shared(e.code,e.headers.get("Retry-After") if e.headers else None)
            raise RuntimeError(f"Search provider returned HTTP {e.code}; no paid fallback used.") from None
        except (URLError, TimeoutError) as e:
            raise RuntimeError(f"Search connection failed: {e}") from None
        if "error" in msg:
            raise RuntimeError(self.provider_failure(str(msg["error"].get("message", "Search rejected the request."))[:240]))
        return msg.get("result", {})

    def search(self, objective, queries):
        return self.call("web_search",{"objective":objective,"search_queries":queries})

    def fetch(self,url,objective):
        return self.call("web_fetch",{"urls":[url],"objective":objective})

    def fetch_articles(self, urls, objective):
        return self.call("web_fetch", {"urls": list(urls)[:ARTICLE_URLS], "objective": objective})

    def can_call(self,reserve=0):
        """Count handshake and tool RPCs, not high-level research lanes."""
        if self.rate_limited or self.blocked_status:
            return False
        cost=3 if self.index==0 else 1
        if self.max_rpc is not None and self.index+cost+reserve>self.max_rpc:
            self.budget_exhausted=True
            return False
        return True

    def call(self,name,arguments):
        if self.index == 0:
            self.rpc("initialize", {"protocolVersion":PROTOCOL,"capabilities":{},"clientInfo":{"name":"Publisher Signal","version":"0.1"}})
            self.rpc("notifications/initialized", {}, notification=True)
        result = self.rpc("tools/call", {"name":name,"arguments":arguments})
        if result.get("isError"):
            raise RuntimeError(self.provider_failure(str(result.get("content", ""))[:280]))
        payload = result.get("structuredContent") or {}
        if not payload:
            blocks = [item["text"] for item in result.get("content", []) if item.get("type") == "text" and "text" in item]
            for block in blocks:
                try:
                    obj = json.loads(block)
                except ValueError:
                    continue
                if isinstance(obj, dict) and "results" in obj:
                    payload = obj
                    break
        return payload or result

def article_key(value):
    """Accept public HTTPS locations only and match exact URL paths, not a domain alone."""
    try:
        u = urlsplit(value)
        host = (u.hostname or "").casefold().rstrip(".")
        if u.scheme != "https" or not host or "." not in host or u.username or u.password or u.port not in (None, 443):
            return None
        if host.endswith((".local", ".localhost", ".internal", ".test", ".example", ".invalid")):
            # Reserved test hosts are never eligible for a live article fetch.
            return None
        try:
            ip_address(host)
        except ValueError:
            pass
        else:
            return None
        if re.search(r"[\s\\]", value) or len(value) > 600:
            return None
        host = host.removeprefix("www.")
        if host in {"linkedin.com","facebook.com","instagram.com","x.com","twitter.com","tiktok.com",
                    "play.google.com","apps.apple.com","youtube.com","youtu.be"}:
            return None
        return urlunsplit(("https", host, u.path.rstrip("/") or "/", u.query, ""))
    except (ValueError, TypeError, AttributeError):
        return None

def research_aliases(app,publisher):
    """Short names for search only: never prove ownership from these aliases."""
    app=re.split(r"[:™®]",app,1)[0].strip()
    app=re.split(r"\s+[-–—|]\s+",app,1)[0].strip()
    company=re.sub(r"(?:[, .]+(?:incorporated|inc|corporation|corp|limited|ltd|llc|llp|gmbh|oy|ab|plc|pvt|ag|sas|bv|nv|pty|co))\.?$","",publisher,flags=re.I)
    # Descriptive storefront developer labels sometimes say "Utility Apps by Brand".
    # The trailing distinctive brand is a search alias, not ownership evidence.
    descriptive=re.fullmatch(r"(.{6,90})\s+by\s+(.{5,65})",company,re.I)
    if descriptive and len(clean(descriptive[2]))>=5 and len(descriptive[2].split())<=5:
        company=descriptive[2]
    return app or publisher,company.strip(" ,.") or publisher

def official_localized_alias(row, identity, ident):
    """Use a read exact store's own product description and legal owner only.
    Never translate a bundle/domain or use a related app, preview or review.
    """
    if row.get("read_mode") not in {"page text","article extract"}:return {}
    u=urlsplit(row.get("url",""))
    if u.scheme!="https" or u.netloc!="play.google.com" or u.path!="/store/apps/details" or parse_qs(u.query).get("id")!=[ident]:return {}
    body=row.get("_text","")
    # Heading content can have a localized title even when the English
    # description and developer section provide a Roman-alphabet identity.
    sections=re.split(r"(?im)^\s*#{0,6}\s*About this (?:app|game)\s*$",body,maxsplit=1)
    primary=re.split(r"(?im)^\s*#{0,6}\s*(?:Ratings and reviews|Data safety|App support|About the developer|More by|Similar apps|Similar games)\s*$",sections[1],maxsplit=1)[0] if len(sections)==2 else ""
    if not primary:return {}
    owner=re.search(r"(?im)^\s*#{0,6}\s*About the developer\s*\n\s*(?:\[)?([A-Z][A-Za-z0-9 &.,'-]{4,100})(?:\]\(https://[^)]+\))?\s*$",body)
    alias=re.search(r"(?m)^\s*(?:\*\*)?([A-Z][A-Za-z0-9 &'-]{5,60})(?:\*\*)? (?:is (?:a|an|the)|is your) (?:(?:video|live|streaming|mobile|gaming|puzzle|music|weather|news|social|entertainment|communication|productivity|utility|free|official) ){1,4}(?:app|application)\b",primary[:1200])
    if not owner or not alias or not re.search(r"(?i)\b(?:ltd|limited|inc|corp|llc)\b",owner[1]):return {}
    return dict(store_legal_owner=owner[1].strip(),store_self_name=alias[1].strip(),store_legal_source=identity["source"])


def localized_discovery_queries(identity):
    label=identity.get("store_self_name","");owner=identity.get("store_legal_owner","")
    if label and owner and identity.get("store_legal_source")==identity.get("source"):
        _,short_owner=research_aliases("",owner)
        _,short_owner=research_aliases("",short_owner)
        # Exact printed self-name and legal owner first, before generic queries.
        return [f'"{label}" "{short_owner}" in-app ad monetization case study',
                f'"{short_owner}" in-app mediation SDK brand demand case study']
    # If the returned exact store is still local-script, its visible links
    # provide search hints even when the English name was not returned.
    # These hints are NEVER evidence that a Latin article names the same app.
    if not re.search(r"[^\x00-\x7f]",identity.get("app","")+identity.get("publisher","")):
        return []
    src=urlsplit(identity.get("source",""))
    if src.netloc!="play.google.com" or parse_qs(src.query).get("id")!=[identity.get("store_id")]:return []
    hints=[]
    for link in identity.get("website_links",[]):
        host=(urlsplit(link.get("url","")).hostname or "").removeprefix("www.")
        root=host.split(".")[0]
        if link.get("role") in {"website","privacy"} and re.fullmatch(r"[a-z][a-z0-9-]{4,35}",root) and root not in hints and root not in {"privacy","support","google","apple","facebook"}:
            hints.append(root)
    return [f'"{hint}" in-app mediation SDK brand demand case study' for hint in hints[:2]]


def web_acquisition_scope(body):
    """Web-to-app conversions are not publisher-side ad yield or app MAU."""
    s=str(body or "")
    web_conversion=(re.search(r"\b(?:web[- ]to[- ]app|from (?:the )?(?:web(?:site)?|browser) to (?:the )?app|website visitors?[^.!?]{0,80}app downloads?)\b",s,re.I)
        and re.search(r"\b(?:download(?:s| goal)?|installs?|conversion(?:s| rate)?)\b",s,re.I))
    seller=(re.search(r"\b(?:in[- ]app|native app)\b[^.!?]{0,120}\b(?:ad revenue|eCPM|ad mediation|bidding)\b",s,re.I)
        and re.search(r"\b(?:integrated|implemented|added|adopted|tested|rolled out)\b[^.!?]{0,120}\b(?:ad mediation|SDK|bidding|ad networks?)\b",s,re.I))
    return bool(web_conversion and not seller)


def case_matches_app_descriptor(app, title, body, ident=""):
    """Short branded titles need an independent app-specific cue.
    Brand alone is insufficient where one publisher has several products.
    """
    brand,_=research_aliases(app,"")
    b=clean(brand); t=clean(title); text=clean(body)
    if len(b)<5 or f" {b} " not in f" {t} " or f" {b} " not in f" {text} ":
        return False
    if re.search(r"\b"+re.escape(b)+r"\s+(?:2|ii|sequel)\b",t):
        return False
    if ident and PACKAGE.fullmatch(ident) and re.search(r"(?<![\w.])"+re.escape(ident)+r"(?![\w.])",body):
        return True
    rest=re.sub(r"\bwi\s+fi\b","wifi",clean(app[len(brand):]))
    text=re.sub(r"\bwi\s+fi\b","wifi",text)
    tokens={w for w in rest.split() if len(w)>=3 and w not in {"app","game","free","the","and","for","with","pro","mobile","android","ios","new","internet","online","access","connectivity","data","service","services"}}
    if len(tokens)<2:return False
    matched=tokens.intersection(text.split())
    return len(matched)>=2 and len(matched)/len(tokens)>=.66 and bool(re.search(r"\b(?:app|application|mobile game)\b",text))

def partner_named_app_case(identity,title,body,ident=""):
    """Resolve an explicitly named app within a trusted owner-titled case.
    A title with only the publisher is not sufficient. The exact store
    identifier, or a shortened named app and all material title descriptors,
    must occur in the article. Keep sibling apps and generic portfolio cases out.
    """
    app=clean(identity.get("app",""))
    _,company=research_aliases("",identity.get("publisher",""))
    owner=clean(company)
    heading=clean(title); content=clean(body)
    # A shortened publisher heading may introduce an exact, measured,
    # tenure-gated rewarded experiment. Require the full store owner in
    # article, distinctive heading token and generic marketing suffix only.
    brand, sep, suffix = str(identity.get("app","")).partition(":")
    if (sep and re.fullmatch(r"(?:puzzles?|story|adventure|game|and|&|\s)+",suffix,re.I)
        and len(owner.split()[0] if owner.split() else "")>=6
        and f" {owner} " in f" {content} "
        and f" {owner.split()[0]} " in f" {heading} "
        and controlled_nonpayer_rollout(body,brand)):
        return True
    if len(owner.replace(" ",""))<5 or f" {owner} " not in f" {heading} " or f" {owner} " not in f" {content} ":
        return False
    if len(app)<7:return False
    if sdk_performance_migration(body,identity.get("app","")) or controlled_predicted_segmentation(body,identity.get("app","")):
        return True
    # A store label may include a leading article omitted in an owner-titled
    # case. Require its exact inline package link and explicitly named
    # seller-side intervention, not another game merely listed in the intro.
    short=app.removeprefix("the ")
    if short!=app and len(short)>=10 and len(short.split())>=2 and ident and PACKAGE.fullmatch(ident):
        anchors=re.finditer(r"\[([^\]\n]+)\]\((https://[^)\s]+)\)",body)
        linked=False
        for anchor in anchors:
            if clean(anchor.group(1)) not in {app,short}:continue
            try:
                link=urlsplit(anchor.group(2).replace("&amp;","&"))
                linked=(link.scheme=="https" and link.netloc=="play.google.com" and link.path=="/store/apps/details" and parse_qs(link.query).get("id")==[ident])
            except ValueError:continue
            if linked:break
        scoped=re.compile(r"\b"+re.escape(short)+r"\b")
        if linked and not re.search(r"\b"+re.escape(short)+r"\s+(?:2|ii|sequel|pro|lite|premium)\b",heading+" "+content):
            for sentence in re.split(r"(?<=[.!?])\s+|[\r\n]+",body):
                q=clean(sentence)
                if (scoped.search(q) and re.search(r"\b(?:integrated|introduced|launched|launching|rolled out|implemented)\b",q)
                        and re.search(r"\brewarded (?:video )?ads?\b",q)
                        and not re.search(r"\b(?:plans?|planned|would|could|might|will|not|never|another app|different app)\b",q)):
                    return True
    board_alias=board_game_store_alias(identity.get("app",""))
    if board_alias!=identity.get("app",""):
        b=clean(board_alias)
        if not re.search(r"\b"+re.escape(b)+r"\s+(?:2|ii|sequel|pro|lite|premium)\b",heading+" "+content):
            if any(re.search(r"\b"+re.escape(b)+r"\b",clean(c)) and re.search(r"\bboard game\b",clean(c))
                   for c in re.split(r"(?<=[.!?])\s+|[\r\n]+",body)):
                return True
    # Storefront marketing titles can append a category after a colon. A
    # trusted owner-titled case must explicitly name the branded title and
    # describe the same category in the same sentence. No brand-only match.
    split=identity.get("app","").split(":",1)
    if len(split)==2:
        brand,desc=map(clean,split)
        variant=r"\b(?:pro|lite|premium|2|ii|sequel|remaster(?:ed)?)\b"
        if (len(brand.replace(" ",""))>=7 and not re.search(variant,desc)
                and not re.search(r"\b"+re.escape(brand)+r"\s+(?:2|ii|sequel|pro|lite|premium)\b",heading+" "+content)):
            named=re.search(r"\b(?:their|its|the) (?:title|game|app) "+re.escape(brand)+r"\b",content)
            # These terms are category aliases, not app- or publisher-specific exceptions.
            category_pairs=((r"(?:car|vehicle) (?:driving|racing)(?: simulator)? game",r"\b(?:driving|racing) (?:simulator )?game\b"),)
            for store_category,article_category in category_pairs:
                if named and re.fullmatch(store_category,desc) and any(
                    re.search(r"\b"+re.escape(brand)+r"\b",clean(sentence)) and re.search(article_category,clean(sentence))
                    for sentence in re.split(r"(?<=[.!?])\s+|[\r\n]+",body)):
                    return True
    # Descriptive utility category suffixes are not separate editions. Require
    # the owner-titled case to explicitly identify the brand as the same
    # utility in a sentence; reject sibling editions in title/body.
    utility_parts=re.split(r"[-–—:]",identity.get("app",""),maxsplit=1)
    if len(utility_parts)==2:
        utility_brand,utility_kind=map(clean,utility_parts)
        if (re.fullmatch(r"[a-z0-9]{7,}",utility_brand)
                and re.fullmatch(r"calculator|unit converter|currency converter|alarm clock|weather forecast|document editor",utility_kind)
                and not re.search(r"\b"+re.escape(utility_brand)+r"\s+(?:[0-9]+|ii|sequel|pro|lite|premium|remaster(?:ed)?)\b",heading+" "+content)):
            for sentence in re.split(r"(?<=[.!?])\s+|[\r\n]+",body):
                normalized=clean(sentence)
                if (re.search(r"\b"+re.escape(utility_brand)+r"\b",normalized)
                        and re.search(r"\b"+re.escape(utility_kind)+r"\b",normalized)
                        and re.search(r"\b(?:app|application|program|tool)\b",normalized)):
                    return True
    # Marketing promises attached to a distinctive single-word brand are not
    # editions. Accept only explicitly named, tested titles from owner-titled
    # articles, not arbitrary hyphenated/storefront suffixes.
    split=re.split(r"[-–—]",identity.get("app",""),maxsplit=1)
    if len(split)==2:
        brand,tagline=map(clean,split)
        if (re.fullmatch(r"[a-z0-9]{8,}",brand)
                and re.fullmatch(r"(?:with )?(?:no (?:daily |weekly |time )?limits?|unlimited (?:play|puzzles|games|access))",tagline)
                and not re.search(r"\b"+re.escape(brand)+r"\s+(?:[0-9]+|ii|sequel|pro|lite|premium|remaster(?:ed)?)\b",heading+" "+content)
                and re.search(r"\b(?:tested|piloted|trialed|implemented|introduced|adopted|integrated)\b[^.!?]{0,100}\b(?:on|in|for) "+re.escape(brand)+r"\b",body.lower())
                and re.search(r"\b"+re.escape(brand)+r" one of (?:their|its|the) (?:largest|leading|top|popular) titles\b|\b"+re.escape(brand)+r" (?:game|app|title)\b",content)):
            return True
    parts=app.split()
    if parts[-1] in {"pro","lite","premium","2","ii","sequel"}:return False
    alias=re.split(r"\s+(?:with|for|featuring)\s+",app,1)[0]
    if len(alias.split())<2 or len(alias)<8:alias=app
    if re.search(r"\b"+re.escape(alias)+r"\s+(?:2|ii|sequel|pro|lite)\b",heading+" "+content):return False
    if not re.search(r"\b"+re.escape(alias)+r"(?:\s+(?:android|ios|mobile))?\s+(?:app|application|game)\b",content):
        return False
    if ident and PACKAGE.fullmatch(ident) and re.search(r"(?<![\w.])"+re.escape(ident)+r"(?![\w.])",body):
        return True
    # Without a link, require the app's distinguishing descriptive suffix
    # explicitly present, including plural variants; exact name is handled
    # separately by the general matching lane.
    descriptors=[w for w in parts[len(alias.split())+1:] if len(w)>=4 and w not in {"free","mobile","android","online","game"}]
    return bool(descriptors and all(re.search(r"\b"+re.escape(w.rstrip("s"))+r"s?\b",content) for w in descriptors))


def mediation_quality_outcome(body):
    """A completed mediation switch with explicit ad-funded revenue and retention.
    Reject generic ROI, planned migrations, and unspecified revenue sources.
    """
    t=re.sub(r"\s+"," ",body)
    tests=r"\b(?:tested|piloted|trialed|adopted|implemented|switched to|moved to)\b[^.!?]{0,100}\bmediation\b"
    for m in re.finditer(tests,t,re.I):
        before=t[max(0,m.start()-80):m.start()].rsplit(".",1)[-1]
        if re.search(r"\b(?:plans?|planning|would|could|might|will|not|never)\b",before,re.I):continue
        context=t[max(0,m.start()-1200):m.end()+1100]
        if (re.search(r"\bin[- ]app advertising\b[^.!?]{0,130}\b(?:primary monetization|majority|\d+%|total revenue)\b",context,re.I)
                and re.search(r"\b(?:total revenue growth|revenue growth|(?:increased?|improved?)\b[^.!?]{0,45}\b(?:total )?revenue)\b",context,re.I)
                and re.search(r"\b(?:several|multiple|different) (?:mediation )?platforms\b",context,re.I)
                and re.search(r"\b(?:better ads? quality|improv\w* ad[s]? quality|inconsistent[^.!?]{0,55}user experiences)\b",context,re.I)
                and re.search(r"\b(?:retention improved|improv\w*[^.!?]{0,45}retention|increase across[^.!?]{0,80}retention)\b",context,re.I)
                and not re.search(r"\b(?:another app|different app|other title|separate app|other game)\b",context,re.I)):
            return True
    return False


def hybrid_ad_revenue_outcome(body):
    """A completed advertising/IAP experiment may report total revenue, not
    separate ad revenue. Require an explicit ad-linked measured result plus
    purchase context; do not promote generic install or ROAS claims.
    """
    t=re.sub(r"\s+"," ",body)
    purchase=r"\b(?:IAP|in[- ]app purchases?|purchase conversion)\b"
    ads=r"\b(?:rewarded (?:video )?ads?|interstitial ads?|banner ads?|native ads?|app[- ]open ads?)\b"
    measure=r"\b(?:total|overall|combined) revenue\b"
    lift=r"\b(?:grew|increased?|boost(?:ed)?|lift(?:ed)?|improved?|generated|higher|growth)\b"
    past=r"\b(?:integrated|implemented|introduced|provided|tested|ran|rolled out|experiment(?:ed)?)\b"
    uncertain=r"\b(?:plans?|planning|will|would|could|might|expects?|aims?|not)\b"
    for m in re.finditer(ads,t,re.I):
        near=t[max(0,m.start()-140):m.end()+160]
        if not re.search(measure,near,re.I) or not re.search(lift,near,re.I):continue
        # Read enough of the measured result and comparison, but not the whole
        # article; preserve the distinction from a forecast or a future goal.
        before=t[max(0,m.start()-55):m.start()].rsplit(".",1)[-1]
        if re.search(uncertain,before,re.I):continue
        window=t[max(0,m.start()-1800):m.end()+850]
        if re.search(purchase,window,re.I) and re.search(past,window,re.I):return True
    return False


def exact_store_brand_case(identity,title,body,ident=""):
    """Exact app-store link or compact co-branded spelling, with a named app.
    Only called for read, trusted partner articles. Avoid generic title-word
    matches and never accept a sequel or a sibling product.
    """
    app=clean(identity.get("app",""))
    publisher=clean(identity.get("publisher",""))
    compact=lambda x:re.sub(r"[^a-z0-9]","",x.lower())
    brand=compact(app)
    if len(brand)<7 or len(set(brand))<5:return False
    words=clean(title)
    body_words=clean(body)
    aliases={app,brand}
    aliases={x for x in aliases if x}
    match=next((x for x in aliases if f" {x} " in f" {words} " and f" {x} " in f" {body_words} "),None)
    if not match or re.search(r"\b"+re.escape(match)+r"\s+(?:2|ii|sequel|pro|lite)\b",words):return False
    # Require either exact listing ID or a single-token brand also matching
    # the store-listed developer and explicitly described as the app.
    if ident and PACKAGE.fullmatch(ident) and re.search(r"(?<![\w.])"+re.escape(ident)+r"(?![\w.])",body):
        return True
    if brand!=compact(publisher) or match!=brand or app==brand:return False
    return bool(re.search(r"\b"+re.escape(match)+r"\s+(?:(?:is|operates|provides)\s+(?:a|an|the)\s+)?(?:[a-z0-9-]+\s+){0,7}(?:app|application)\b",body_words))


def corroborated_short_app_case(identity,title,body,ident=""):
    """Short brands are accepted only with trusted publisher/app corroboration.
    An app-like word in a case title and unrelated mention are not sufficient.
    """
    label,publisher=research_aliases(identity.get("app",""),identity.get("publisher",""))
    brand,company=clean(label),clean(publisher)
    title_words,body_words=clean(title),clean(body)
    if not 3<=len(brand)<=12 or f" {brand} " not in f" {title_words} " or f" {brand} " not in f" {body_words} ":
        return False
    if re.search(r"\b"+re.escape(brand)+r"\s+(?:2|ii|sequel)\b",title_words):return False
    if ident and PACKAGE.fullmatch(ident) and re.search(r"(?<![\w.])"+re.escape(ident)+r"(?![\w.])",body):return True
    explicit_app=bool(re.search(r"\b"+re.escape(brand)+r"\s+(?:(?:is|operates|provides)\s+(?:a|an|the)\s+)?(?:[a-z0-9-]+\s+){0,7}(?:app|application|platform)\b",body_words,re.I))
    if not explicit_app:return False
    if len(company)>=7 and f" {company} " in f" {body_words} ":return True
    # A distinctive short store brand can also be corroborated by its exact
    # store-linked developer domain (not a third-party privacy/support URL).
    # The article must explicitly describe the named app and appear on a
    # reviewed partner site; caller enforces actual read and approved host.
    compact=lambda value:re.sub(r"[^a-z0-9]","",value.lower())
    normalized=compact(brand)
    if len(normalized)>=8 and len(set(normalized))>=5:
        for link in identity.get("website_links",[]):
            if link.get("role","").lower() not in {"website","developer website","developer site","developer"}:continue
            host=(urlsplit(link.get("url","")).hostname or "").lower().removeprefix("www.")
            labels=host.split(".")
            if len(labels)==2 and compact(labels[0])==normalized:return True
    return brand==company and bool(re.search(r"\d",brand) and re.search(r"[a-z]",brand))

def verified_format_case_scope(brand, publisher, title, body):
    """Verified named brand/publisher case: scope remains publisher-level.
    A similar title, bare brand mention, another unrelated title, or planned
    format cannot turn into an app-specific placement claim.
    """
    b=clean(brand); p=clean(research_aliases("",publisher)[1]); t=clean(title); text=clean(body)
    labels={x for x in (b,p) if len(x.replace(" ",""))>=5}
    named=next((x for x in sorted(labels,key=len,reverse=True) if f" {x} " in f" {t} " and f" {x} " in f" {text} "),None)
    if not named:return False
    if re.search(r"\b"+re.escape(named)+r"\s+(?:2|ii|sequel)\b",t):return False
    if not implemented_format_evidence(body):return False
    # Portfolio claims should explicitly concern the publisher's portfolio;
    # branded app case must describe an implemented format for the named brand.
    if re.search(r"\b(?:app|apps|application|game|gaming|mobile)\s+portfolio\b",body,re.I):return True
    raw=re.sub(r"\s+"," ",body)
    return bool(re.search(r"\b"+re.escape(named).replace(r"\ ",r"\s+")+r"(?:'s|’s)?\s+(?:(?:mobile|news|video|audio|gaming|digital)\s+){0,3}(?:app|application|platform|SDK|format|team)\b",raw,re.I)
        or re.search(r"\b"+re.escape(named).replace(r"\ ",r"\s+")+r"\s+(?:integrated|implemented|introduced|launched|activated|leveraged|incorporated)\b[^.!?]{0,160}\b(?:SDK|ad formats?|native|outstream|rewarded|interstitial)\b",raw,re.I))

def co_branded_app_case(identity,title,body):
    """A descriptive 'Product by Brand' title is not the bare app name.
    Match only the verified publisher brand and the same explicit app category
    in the read case. No fuzzy company-only or unrelated portfolio match.
    """
    app=identity.get("app","")
    publisher=identity.get("publisher","")
    m=re.fullmatch(r"(.{3,90})\s+by\s+(.{5,70})",app,re.I)
    if not m:return False
    descriptor,brand=clean(m[1]),clean(m[2])
    _,company=research_aliases("",publisher)
    if brand!=clean(company) or len(brand)<5:return False
    t=clean(title);b=clean(body)
    if f" {brand} " not in f" {t} " or f" {brand} " not in f" {b} ":return False
    # Require a storefront category term also present in the descriptor;
    # only explicit product/app references are accepted, not bare keywords.
    category=clean(identity.get("category") or "")
    if len(category)<4 or " " in category or category not in descriptor.split():return False
    relation=(r"\b"+re.escape(category)+r"(?: [a-z]+){0,3} (?:app|application)s?\b")
    if not re.search(relation,b):return False
    if re.search(r"\b"+re.escape(brand)+r"\s+(?:2|ii|sequel)\b",t):return False
    return True

def partner_queries(app,publisher):
    app,company=research_aliases(app,publisher)
    # Separate partner hosts rather than an OR query with mixed business goals.
    return [f'"{app}" "rewarded ads" site:admob.google.com/home/resources/',
            f'"{app}" "{company}" ad monetization case study',
            f'("{app}" OR "{company}") (rewarded ads OR ARPDAU OR IAP) site:unity.com',
            f'("{app}" OR "{company}") (ad revenue OR mediation OR "SDK" OR stability) case study site:admob.google.com',
            f'"{company}" (ad monetization OR rewarded ads OR mediation OR ad revenue) case study portfolio',
            f'"{app}" (header bidding OR waterfall OR bidder pool) monetization partner case study']

def case_family_key(url,title=""):
    key=article_key(url)
    if not key:return None
    u=urlsplit(key); host=(u.hostname or "").removeprefix("www.")
    if host in {"unity.com","is.com","ironsource.com"}:
        parts=[p for p in u.path.strip("/").split("/") if p]
        if parts and re.fullmatch(r"[a-z]{2}(?:-[a-z]{2})?",parts[0],re.I):parts=parts[1:]
        slug=parts[-1] if parts else ""
        if len(slug)>=10 and len(slug.split("-"))>=2:
            return ("unity-family",slug)
        clean_title=re.sub(r"\s*[|–—-]\s*(?:Unity|ironSource)\s*$","",title,flags=re.I)
        if len(clean(clean_title))>=30:return ("unity-title",clean(clean_title))
    return ("url",key)

def select_article_urls(evidence, catalog):
    """Read at most one reviewed bookmark and then the strongest independent search leads."""
    ordered = sorted(evidence, key=lambda row: (bool(row.get("lifecycle_lead")),row.get("kind") in {"Publisher no-ad policy lead","Publisher ad-design lead","Publisher monetization lead"},not row.get("context_only"),
                     row.get("partner_case",False) and row.get("monetization",False), row.get("monetization", False), row.get("exact_app", False), row.get("product_doc", False), row.get("liveops_hint",False), bool(row.get("date"))), reverse=True)
    # Reserve one of the three reads for the strongest issuer report, when available.
    reports=sorted((r for r in ordered if r.get("business_report")),
                   key=lambda r:(r.get("preview_relevant",False),r.get("date") or "", "sec.gov/Archives/" in r["source"],
                                 bool(re.search(r"reports|results|earnings",r["title"],re.I))),reverse=True)
    all_urls = [r["source"] for r in ordered if r.get("lifecycle_lead")][:1] + [r["source"] for r in reports[:1]] + list(catalog[:1]) + [r["source"] for r in ordered if not r.get("business_report")] + [r["source"] for r in reports[1:]] + list(catalog[1:])
    selected, seen, families = [], set(), set()
    titles={r["source"]:r.get("title","") for r in evidence}
    for url in all_urls:
        key = article_key(url)
        family=case_family_key(url,titles.get(url,""))
        if key and key not in seen and family not in families and not u_is_index(url,titles.get(url,"")):
            selected.append(url)
            seen.add(key);families.add(family)
        if len(selected) >= ARTICLE_URLS:
            break
    return selected

def source_rows(result, article=False):
    output = []
    for row in (result.get("results") or [])[:40]:
        if not isinstance(row, dict):
            continue
        url = row.get("url") or ""
        if not isinstance(url,str):
            continue
        try:
            parsed = urlsplit(url)
        except ValueError:
            continue
        if parsed.scheme != "https" or not parsed.hostname or parsed.username:
            continue
        full = row.get("full_content")
        excerpts = row.get("excerpts") or []
        if not isinstance(excerpts,list):
            excerpts = [excerpts]
        body = "\n".join(x for x in excerpts if isinstance(x,str))[:14000]
        if isinstance(full,str) and (article or not body):
            body = (full[:3000] + "\n" + body + "\n" + full[3000:16000])[:26000] if article and body else full[:26000]
        title=row.get("title") or parsed.hostname
        output.append({"url":url, "title":str(title)[:200],
                       "date":row.get("publish_date"), "_text":body,
                       "read_mode":"page text" if article and isinstance(full,str) and full.strip() else
                                   "article extract" if article else "search preview"})
    return output

def clean_store_title(title):
    """The listing's SEO title can have store boilerplate in multiple languages."""
    parts=re.split(r"\s+[-–—|]\s+",title.strip())
    if len(parts)>1 and re.search(r"\b(?:Google Play|App Store)\b",parts[-1],re.I):
        parts=parts[:-1]
    return " - ".join(parts).strip()

def store_signals(text):
    from store_disclosure import before_unrelated, iap_in_primary, child_audience_disclosed
    own_listing=before_unrelated(text)
    found=[]
    patterns=(
        (r"watch (?:an |a video )?ads?(?: video)? (?:to|for) (?:get |earn |unlock |receive )?(?:a |extra |more )?hints?", "watch an ad for a hint"),
        (r"watch (?:an |a video )?ads?(?: video)? (?:to|for) (?:get |earn |receive )?(?:extra |more )?coins", "watch an ad for coins"),
        (r"watch (?:an |a video )?ads?(?: video)? to (?:revive|continue the run)", "watch an ad to continue a run"),
    )
    for pattern, label in patterns:
        if re.search(pattern,own_listing,re.I):
            found.append(label)
    size=re.search(r"(?:^|\n)\s*(?:App size|Download size|Size)\s*[: ]*\s*(\d+(?:\.\d+)?\s*(?:MB|GB))\b",text,re.I)
    review_part=re.split(r"(?:^|\n)\s*#{0,6}\s*(?:Ratings and reviews|User reviews|Ratings & Reviews)\s*(?:\n|$)",text,maxsplit=1,flags=re.I)
    keywords=[]
    if len(review_part)==2:
        body=re.split(r"(?:^|\n)\s*#{1,6}\s+",review_part[1],maxsplit=1)[0][:2500]
        for term,pattern in (("crashes",r"\bcrash(?:es|ed|ing)?\b"),("lag",r"\blag(?:s|ging|gy)?\b"),("ANRs",r"\b(?:anrs?|app not responding)\b")):
            if re.search(pattern,body,re.I):
                keywords.append(term)
    # Product attributes from listing material, not unrelated user reviews.
    main=review_part[0]
    # Prefer the listing description over developer names, navigation, similar
    # apps and legal/support footer. If no heading is supplied, keep the
    # bounded listing text but require concrete product phrases.
    about=re.search(r"(?:^|\n)\s*#{0,6}\s*About this (?:app|game)\s*(?:\n|$)",main,re.I)
    if about:main=main[about.end():]
    main=re.split(r"(?:^|\n)\s*#{0,6}\s*(?:App support|Data safety|About the developer|More by|Similar games|Similar apps|Flag as inappropriate|Ratings and reviews|What's new|What’s new)\s*(?:\n|$)",main,maxsplit=1,flags=re.I)[0]
    # Keep explicit product facts separate from inferred monetization opportunities.
    sections=re.split(r"(?:^|\n)\s*#{0,6}\s*(?:What[’']?s new|What is new)\s*(?:\n|$)",text,maxsplit=1,flags=re.I)
    if len(sections)==1:
        sections=re.split(r"\bWhat[’']?s new\b\s*[:–-]\s*",text,maxsplit=1,flags=re.I)
    notes=re.split(r"\n\s*(?:#{1,6}\s+|App support|Data safety|About the developer|More by|Similar games|Flag as inappropriate)",sections[1],maxsplit=1,flags=re.I)[0][:600] if len(sections)==2 else ""
    # A bakery/restaurant is often the decorative setting of a puzzle.
    # Cooking and serving must be documented player actions, with timing
    # explicit before calling it timed. Generic levels/customers are not proof.
    puzzle_mechanics=bool(re.search(r"\b(?:match[- ]?3|match three|match (?:three|3) (?:tiles|pieces|items)|swap (?:tiles|pieces|items)|solve (?:the |fun |challenging )?puzzles)\b",main,re.I))
    serving_actions=bool(re.search(r"\b(?:serve (?:hungry |waiting |your )?customers?|serving (?:hungry |waiting |your )?customers?|fulfil[l]? (?:customer |food )?orders?|prepare (?:and serve )?(?:meals?|dishes?|food|orders?)|cook (?:and serve|dishes?|meals?|food))\b",main,re.I))
    cooking_timed=bool(serving_actions and re.search(r"\b(?:time management|before orders? expire|before (?:the )?timer|against the clock|timed (?:orders?|cooking|serving)|time limits?|countdown)\b",main,re.I))
    features={
        "child_directed":child_audience_disclosed(text),
        "gameplay_identity":bool(re.search(r"\b(?:role[- ]playing game|RPG|MMORPG|match[- ]?3 puzzle game|strategy board game|endless runner)\b",main,re.I)
            and re.search(r"\b(?:players?|monsters?|dungeons?|quests?|battle|gameplay|levels?|puzzles?|opponents?)\b",main,re.I)) or bool(re.search(r"(?im)^\s*#{0,6}\s*About this game\s*$",review_part[0])),
        "financial_transactions":bool(re.search(r"\b(?:digital bank|e.wallet|wallet|banking|savings?|credit cards?|financial services|payments?)\b",main,re.I) and re.search(r"\b(?:pay(?:ing)? bills?|send money|transfer(?:s|ring)? money|account balances?|QR (?:codes?|payments?)|transaction(?:s)?|deposit funds)\b",main,re.I)),
        "walking_rewards":bool(re.search(r"\b(?:step counter|walking|steps?)\b",main,re.I) and re.search(r"\b(?:rewards?|earn|gift cards?|cash|points?)\b",main,re.I)),
        "editorial_feed":bool(re.search(r"\b(?:news|headlines?|journalism|articles?|editorial)\b",main,re.I) and re.search(r"\b(?:feed|curat\w+|stories|reading|updates?)\b",main,re.I)),
        "video_entertainment":bool(re.search(r"\b(?:stream(?:s|ing)?|watch|video|TV)\b",main,re.I) and re.search(r"\b(?:movies?|series|shows?|episodes?|channels?|entertainment)\b",main,re.I)),
        "language_learning":bool(re.search(r"\b(?:language learning|learn languages?|learn (?:English|Spanish|French)|vocabulary)\b",main,re.I) and re.search(r"\b(?:lessons?|practice|exercises?|quizzes?)\b",main,re.I)),
        "competitive_matches":bool(re.search(r"\b(?:tournaments?|matches|multiplayer|fight clubs?|leaderboards?)\b",main,re.I) and re.search(r"\b(?:players?|opponents?|competitions?|races?|fighters?)\b",main,re.I)),
        "runner_game":bool(re.search(r"\b(?:endless runner|running game|runner game|run through|running action)\b",main,re.I) and re.search(r"\b(?:jump(?:s|ing)?|slide|sliding|obstacles?|run(?:s|ning)?|collect(?:ing)? (?:coins|items|jellies))\b",main,re.I)),
        "level_puzzles":puzzle_mechanics or bool(re.search(r"\b(?:puzzles?|puzzle games?|bubble shooter|match[- ]?3|crosswords?)\b",main,re.I) and re.search(r"\b(?:levels?|solve|solving|complete|completing|hints?)\b",main,re.I)),
        "vehicle_racing":bool(re.search(r"\b(?:racing|rally|driving|parking)\b",main,re.I) and re.search(r"\b(?:cars?|vehicles?|trucks?|motorbikes?|motorcycles?|racecars?|karts?|race tracks?|parking lots?)\b",main,re.I)),
        "battle_progression":bool(re.search(r"\b(?:battles|battling|fight(?:s|ing)?|combat|battle against|battle enemies|battle opponents)\b",main,re.I) and re.search(r"\b(?:armor|armour|equipment|potions?|gear|weapon upgrades?)\b",main,re.I)),
        "survival_defence":bool(re.search(r"\b(?:survive|survival|dawn|night)\b",main,re.I) and re.search(r"\b(?:tower.defen[cs]e|defen[cs]e|defend|monster|devil|room|attack)\w*\b",main,re.I)),
        "driving_missions":bool(re.search(r"\b(?:cars?|trucks?|motorbikes?|motorcycles?|vehicles?|racecars?|karts?|parking lots?|drive (?:a|your|the) (?:car|truck|vehicle))\b",main,re.I)
                              and re.search(r"\b(?:missions?|stunts?|free.roam|open.world)\b",main,re.I)),
        "merge_puzzles":bool(re.search(r"\b(?:merge|merging)\b",main,re.I) and re.search(r"\b(?:puzzles?|story|levels?|items?)\b",main,re.I)),
        "performance_update":bool(re.search(r"\b(?:improv\w*|optim[izs]\w*|enhanc\w*)\b.{0,40}\b(?:performance|stability|low.end devices)\b|\b(?:performance|stability)\b.{0,40}\b(?:improv\w*|optim[izs]\w*)\b",notes,re.I|re.S)),
        "stunt_update":bool(re.search(r"\b(?:new|added)\b.{0,30}\bstunt(?:s| levels?)?\b|\bstunt(?:s| levels?)?\b.{0,30}\badded\b",notes,re.I|re.S)),
        "content_update":bool(re.search(r"\b(?:new|added)\b.{0,30}\b(?:levels|chapters|missions|modes|events)\b",notes,re.I|re.S)),
        "daily_games":bool(re.search(r"\bdaily\b.{0,50}\b(?:games?|puzzles?|crosswords?)\b|\b(?:games?|puzzles?|crosswords?)\b.{0,50}\bdaily\b",main,re.I)),
        "membership":bool(re.search(r"\b(?:membership|members.only|VIP members|subscription|paid members)\b",main,re.I)),
        "immersive_game":bool(re.search(r"\bMMORPG\b|open[- ]world.{0,30}\b(?:game|RPG)\b|\b(?:multiplayer role.playing|immersive RPG)\b",main,re.I)),
        "live_audio":bool(re.search(r"\b(?:radio stations?|internet radio|live radio|FM radio)\b",main,re.I) and re.search(r"\b(?:listen|listening|tune in|stream|playback)\w*\b",main,re.I)),
        "episodic_audio":bool(re.search(r"\b(?:audio stor(?:y|ies)|audio series|audio drama|audiobooks?|serialized audio)\b",main,re.I) and re.search(r"\b(?:episode|chapter|listen|listening|series)\w*\b",main,re.I)),
        "episodic_video":bool(re.search(r"\b(?:short drama|vertical drama|short films?|short-form video|mini drama|drama series)\w*\b",main,re.I) and re.search(r"\b(?:episodes?|chapters?|watch|unlock|stream)\w*\b",main,re.I)),
        "alarm_utility":bool(re.search(r"\b(?:alarm clock|wake[- ]up alarm|wake[- ]up mission|alarm dismissal)\b",main,re.I) and re.search(r"\b(?:wake|sleep|alarm|dismiss)\w*\b",main,re.I)),
        "transport_live_status":bool(re.search(r"\b(?:live train status|train running status|live bus status|live departure|real.time transit|train tracking)\b",main,re.I)),
        "document_editing":bool(re.search(r"\b(?:document editor|edit documents?|office suite|spreadsheet editor|edit PDF|edit files)\b",main,re.I)),
        "weather_alerts":bool(re.search(r"\b(?:weather forecast|weather alerts?|meteorolog\w*|rain radar)\b",main,re.I) and re.search(r"\b(?:alerts?|warnings?|radar|storms?|forecast)\w*\b",main,re.I)),
        "live_scores":bool(re.search(r"\b(?:live scores?|live results?|match alerts?|live match updates?|ball.by.ball)\b",main,re.I) and re.search(r"\b(?:football|soccer|cricket|sports?|matches?)\b",main,re.I)),
        "vpn_connection":bool(re.search(r"\b(?:VPN|virtual private network)\b",main,re.I) and re.search(r"\b(?:connect|connection|privacy|proxy|bandwidth)\w*\b",main,re.I)),
        "call_identity":bool(re.search(r"\b(?:caller ID|caller identification|spam calls?|call blocking)\b",main,re.I) and re.search(r"\b(?:calls?|phone|dialer)\b",main,re.I)),
        "image_makeover":bool(re.search(r"\b(?:makeup|makeover|face swap|face editing|beauty filter|virtual makeup)\b",main,re.I) and re.search(r"\b(?:AI|virtual|photo|image|face|try.on)\b",main,re.I)),
        "timed_cooking_game":cooking_timed,
        "cooking_game":serving_actions and not puzzle_mechanics and not cooking_timed,
        "photo_sharing":bool(re.search(r"\b(?:photo[- ]sharing|share photos?|send pictures?|send photos?)\b",main,re.I) and re.search(r"\b(?:friends?|family|home screen|widget|feed|messages?)\b",main,re.I)),
        "photo_tools":bool(re.search(r"\b(?:photos?|images?|gallery|camera)\b",main,re.I) and re.search(r"\b(?:edit|editing|retouch|filters?|photo enhancer|organize|organise|recover)\w*\b",main,re.I)),
        "health_tracking":bool(re.search(r"\b(?:health|fitness|wellness|pregnancy|period tracking|medical|nutrition|calorie)\b",main,re.I) and re.search(r"\b(?:tracker|tracking|log|monitor|record|daily)\w*\b",main,re.I)),
        "editorial_video":bool(re.search(r"\b(?:newsroom|journalism|editorial content|news articles?|news & magazines|celebrity news|breaking(?: [a-z]+){0,3} news)\b",main,re.I) and re.search(r"\b(?:videos?|video content)\b",main,re.I)),
    }
    return {"iap_disclosed":iap_in_primary(text),
            "product_features":features,
            "placement_evidence":found,"listing_size":size.group(1) if size else None,
            "review_keywords":keywords}

def official_sites(text):
    links=re.findall(r"\[(?:Website|public Website|Developer Website|App Support Website|App Support)\]\((https?://[^)\s]+)\)",text,re.I)
    hosts=[]
    for link in links:
        key=article_key(re.sub(r"^http:", "https:", link))
        if key:
            hosts.append(urlsplit(key).hostname)
    return tuple(dict.fromkeys(hosts))

def sponsorship_offer(body):
    formats=(
        (r"sponsorship of online tournaments?|online tournament[- ]sponsorship|sponsor (?:an? |our |the )?online tournaments?", "online tournament sponsorships"),
        (r"sponsorship of (?:live )?broadcasts?|broadcast[- ]sponsorship|sponsor (?:an? |our |the )?(?:live )?broadcasts?", "broadcast sponsorships"),
    )
    if re.search(r"\b(?:no longer|discontinued|closed to|do not offer|not offering)\b.{0,90}\bsponsor",body,re.I):
        return None
    if re.search(r"\b(?:offer\w*|opportunit\w+|packages?|partner with|contact|help brands|how brands)\b",body,re.I):
        for pattern,label in formats:
            if re.search(r"\b(?:"+pattern+r")\b",body,re.I):
                return label
    return None

def exact_listing(rows, ident):
    from revenue_model import paid_ad_plan
    from store_disclosure import store_badges
    for row in rows:
        u = urlsplit(row["url"])
        if (PACKAGE.fullmatch(ident) and u.netloc == "play.google.com" and u.path == "/store/apps/details"
                and parse_qs(u.query).get("id") == [ident]):
            match = re.search(r"\[([^\]\n]{2,100})\]\(https://play\.google\.com/store/apps/(?:dev\?id=|developer\?id=)", row["_text"])
            if match:
                return {"app":clean_store_title(row["title"]), "publisher":match.group(1), "source":row["url"], "platform":"Android", "store_id":ident, "store_read_mode":row.get("read_mode","search preview"), "ads_disclosed":store_badges(row["_text"])["ads_disclosed"], "ad_disclosure_mode":row.get("read_mode","search preview") if store_badges(row["_text"])["ads_disclosed"] else None, "official_sites":official_sites(row["_text"]), "website_links":store_links(row["_text"],article_key), "paid_ad_plan":paid_ad_plan(row["_text"],clean_store_title(row["title"]),row["url"],row.get("read_mode")), "review_ad_evidence":review_evidence(row["_text"],match.group(1),row["url"]) if row.get("read_mode") in {"page text","article extract"} else [], **store_signals(row["_text"])}
        if u.netloc == "apps.apple.com" and APP_ID.fullmatch(ident) and u.path.rstrip("/").endswith("/id"+ident):
            match = re.search(r"Developer\s*\n+\s*([^\n]{2,100})",row["_text"])
            if match:
                return {"app":clean_store_title(row["title"]),"publisher":match.group(1),"source":row["url"],"ads_disclosed":store_badges(row["_text"])["ads_disclosed"], "platform":"iOS", "store_id":ident, "store_read_mode":row.get("read_mode","search preview"), "ad_disclosure_mode":row.get("read_mode","search preview") if store_badges(row["_text"])["ads_disclosed"] else None, "official_sites":official_sites(row["_text"]), "website_links":store_links(row["_text"],article_key), "paid_ad_plan":paid_ad_plan(row["_text"],clean_store_title(row["title"]),row["url"],row.get("read_mode")), **store_signals(row["_text"])}
    for row in rows:
        u=urlsplit(row["url"])
        if u.netloc != "play.google.com" or u.path not in {"/store/apps/developer","/store/apps/dev"}:
            continue
        match=re.fullmatch(r"(?:Android )?Apps by (.+) on Google Play",row["title"])
        if not match:
            continue
        listing=f"https://play.google.com/store/apps/details?id={ident}"
        name=match.group(1)
        hit=re.search(r"\[([^\]\n]+)\]\("+re.escape(listing)+r"(?:&[^ )]*)?\)",row["_text"])
        if hit:
            label=hit.group(1).removeprefix("Screenshot image Thumbnail image ")
            title=label.split(" "+name,1)[0].strip() or ident
            return {"app":title,"publisher":name,"source":row["url"],"listing":listing,"ads_disclosed":False}
    return None

def u_is_index(url,title=""):
    path = urlsplit(url).path.rstrip("/")
    slug=path.rsplit("/",1)[-1]
    # Aggregator vendor profile / list pages are not an individual app case.
    return slug in {"case-studies","success-stories","case","casestudies"} or (
        bool(re.search(r"/(?:company|companies|vendor|vendors|provider|providers)/[^/]+$",path,re.I))
        and bool(re.search(r"\bcase studies\b.{0,55}\bcustomer (?:success(?:es)?|stories)\b",title,re.I)))

class Desk:
    def __init__(self, client_factory=Search, sec_factory=None, google_factory=None):
        self.client_factory=client_factory
        self.sec_factory=sec_factory or (SecDesk if client_factory is Search else None)
        self.google_factory=google_factory or (GooglePublic if client_factory is Search else None)
    def research(self, value, recipient_focus=None, deep=False, reviewed_sources=None, economical=False, source_only=False, *, appgoblin_enabled=True):
        ident=normalize(value)
        started=time.monotonic()
        out={"input":ident,"identity":None,"evidence":[],"appgoblin":None,"status":"identity_unverified","errors":[],"searches":0,
             "article_check":{"attempted":0,"read":0,"matched":0},"article_results":[],"research_lanes":[],"website_checks":[],"website_calls":0,"store_direct_calls":0}
        client=self.client_factory()
        owner_cik_hint=None
        early_google=False
        early_sec=False
        direct_evidence=[]
        if economical and isinstance(client,Search):client.max_rpc=10
        def available(reserve=0):
            if economical and isinstance(client,Search):
                return client.can_call(reserve)
            return not (getattr(client,"rate_limited",False) or getattr(client,"blocked_status",None))
        ios_bundle=ident.startswith("ios:")
        if ios_bundle:ident=ident[4:]
        is_ios=bool(ios_bundle or APP_ID.fullmatch(ident))
        is_id=bool(PACKAGE.fullmatch(ident) or APP_ID.fullmatch(ident))
        google=self.google_factory() if self.google_factory else None
        if google and is_id and not is_ios:
            if isinstance(google,GooglePublic):google.feature_parser=store_signals
            direct=google.listing(ident)
            out["research_lanes"].append("Public Google Play exact listing metadata")
            if direct:out["identity"]=direct
        if is_ios:
            # Direct official lookup is independent of the web search provider.
            # Try a second storefront only if the first has no matching app.
            try:
                submitted_country=None
                if value.strip().startswith("https://"):
                    parts=urlsplit(value.strip()).path.strip("/").split("/")
                    if parts and re.fullmatch(r"[a-z]{2}",parts[0],re.I):submitted_country=parts[0].upper()
                for country in dict.fromkeys(c for c in (submitted_country,"US","IN","GB","JP","KR") if c):
                    app_record=apple_lookup(ident,country)
                    if app_record:
                        out["identity"]=apple_identity(app_record,store_signals,article_key)
                        ident=out["identity"]["store_id"]
                        out["resolved_store_id"]=ident
                        break
                out["research_lanes"].append("Apple exact-ID lookup")
            except (URLError,TimeoutError,ValueError,TypeError,KeyError):
                out["errors"].append("Official Apple metadata lookup unavailable; checking exact store listing.")
            if ios_bundle and not out["identity"]:
                out["errors"].append("iOS bundle ID could not be resolved to its numeric App Store ID.")
        # Independent provider lane: don't lose app-level evidence when the store/search fails.
        if is_id and not (ios_bundle and not APP_ID.fullmatch(ident)):
            out["appgoblin"]=signals(ident) if appgoblin_enabled else {"status":"disabled","source":f"https://appgoblin.info/apps/{ident}","calls":0}
        try:
            # Do the documented independent paths first, rather than waiting
            # until a general web provider has exhausted its quota. No known
            # app names or case URLs are supplied to discovery.
            if (economical or source_only) and out.get("identity"):
                exact=out["identity"]
                if deep and google:
                    early_google=True
                    out["research_lanes"].append("Public Google advertising resource sitemaps and exact case reads")
                    out["evidence"].extend(google.cases(exact))
                if deep and self.sec_factory:
                    early_sec=True
                    sec=self.sec_factory()
                    out["research_lanes"].append("Official SEC exact-issuer reports")
                    out["evidence"].extend(sec.find(exact["publisher"],exact["app"]))
                    out["sec_calls"]=sec.calls;out["sec_errors"]=sec.errors
                initial=ranked_suggest(exact,out["evidence"],out["appgoblin"],recipient_focus)
                if deep and isinstance(google,GooglePublic) and not (initial and initial.get("hold_outreach")):
                    partner=PartnerPublic()
                    out["research_lanes"].append("Independent official ad-partner case hubs")
                    sdk_detections=((out.get("appgoblin") or {}).get("summaries",{}).get("sdk_scan",{}).get("detections",{}))
                    hints=[]
                    if isinstance(sdk_detections,dict):
                        for vendors in sdk_detections.values():
                            if not isinstance(vendors,(list,tuple,set)):continue
                            for vendor in vendors:
                                v=str(vendor).lower().strip()
                                hints.append({"levelplay":"unity","ironsource":"unity","unity ads":"unity"}.get(v,v))
                    out["evidence"].extend(partner.cases(exact,partner_hints=hints))
                    out["partner_public_calls"]=partner.calls
                    out["partner_public_errors"]=partner.errors
                    initial=ranked_suggest(exact,out["evidence"],out["appgoblin"],recipient_focus)
                direct_evidence=out["evidence"][:]
                if initial and initial.get("score",0)>=94 and initial.get("angle","").startswith("Historical ") and initial.get("level")!="qualification" and not initial.get("cached_historical_case") and not exact.get("website_links") and not (reviewed_sources and reviewed_sources(exact["publisher"])):
                    out["efficient_early_exit"]=True
                if source_only or out.get("efficient_early_exit"):
                    out["recommendation"]=initial;out["pitch"]=(initial or {}).get("opener")
                    out["status"]="company_evidence"
                    return out
            if source_only:
                out["status"]="identity_unverified"
                return out
            direct_rows=[]
            direct_attempt=False
            direct_verified=None
            if is_id and not (ios_bundle and not APP_ID.fullmatch(ident)) and hasattr(client,"fetch") and not getattr(client,"rate_limited",False) and not getattr(client,"blocked_status",None):
                direct_attempt=True;out["store_direct_calls"]+=1
                exact_url=(out["identity"] or {}).get("source") if is_ios else f"https://play.google.com/store/apps/details?id={ident}&hl=en"
                if not exact_url:exact_url=f"https://apps.apple.com/us/app/id{ident}"
                try:
                    direct_rows=source_rows(client.fetch(exact_url,"Open the exact official store listing. Preserve actual markdown link anchors and URLs for Website, Developer Website, App Support, Privacy Policy and linked developer account. Include exact app name, developer, actual English self-name in the primary product description if printed and About the developer legal name as separate headings, ad/IAP disclosures, explicit child-directed target audience or Play Families policy badge and product description, formats and release notes. Preserve the primary Ratings and reviews section only when dated ad-related feedback and the exact publisher response label are visible (ad sound, dismissal, frequency, delivery or creative quality). Omit reviewer names and unrelated personal data."),article=True)
                    candidate=exact_listing(direct_rows,ident)
                    direct_verified=candidate
                    if candidate and not out["identity"]:out["identity"]=candidate
                    out["research_lanes"].append("Direct store listing")
                except (RuntimeError,ValueError,TypeError) as err:out["errors"].append("Direct store read unavailable; checking public store search.")
            # Skip redundant search only when the exact fetched listing already
            # supplied identity, developer website and concrete product detail.
            enough_store=bool(direct_verified and direct_verified.get("website_links") and
                              (any(direct_verified.get("product_features",{}).values()) or direct_verified.get("placement_evidence")))
            if getattr(client,"rate_limited",False) or getattr(client,"blocked_status",None):
                if not out["identity"]:raise RuntimeError("Search unavailable; exact store identity not verified.")
                identity=[]
            elif enough_store:
                identity=[]
                out["research_lanes"].append("Exact store read sufficient; duplicate identity search skipped")
            else:
                out["searches"]+=1
                try:
                    identity=source_rows(client.search("Find the exact official Google Play or Apple App Store publisher listing. Include the exact app listing's ad disclosure, explicit child-directed audience or Play Families policy badge, app name, developer, description, daily games/content, membership or subscription, video, specific gameplay mechanics or app features, the current What’s new section (release notes, feature additions, performance improvements), and existing ad placements if explicitly documented. Preserve the actual Website, Developer Website, App Support and Privacy Policy link URLs as markdown anchors. Use only public product and company evidence, not individuals.",[f"{ident} app official store",f"site:{'apps.apple.com' if is_ios else 'play.google.com'} {ident} official listing"]))
                except (RuntimeError,ValueError) as err:
                    if not out["identity"]:raise
                    out["errors"].append(str(err))
                    identity=[]
            found=exact_listing(direct_rows+identity,ident)
            if found and out["identity"]:
                original=out["identity"]
                if original.get("store_read_mode") not in {"page text","article extract","official metadata"} and found.get("store_read_mode") in {"page text","article extract","official metadata"}:original["store_read_mode"]=found["store_read_mode"]
                # Exact store-page signals complement, never replace Apple identity.
                original["iap_disclosed"]=bool(original.get("iap_disclosed") or found.get("iap_disclosed"))
                original.update(merge_ad_disclosure(original,found))
                original["product_features"]={k:bool(original.get("product_features",{}).get(k) or found.get("product_features",{}).get(k)) for k in set(original.get("product_features",{}))|set(found.get("product_features",{}))}
                original["official_sites"]=tuple(dict.fromkeys((*original.get("official_sites",()),*found.get("official_sites",()))))
                original["website_links"]=merge_links(original.get("website_links"),found.get("website_links"))
                original["placement_evidence"]=list(dict.fromkeys(original.get("placement_evidence",[])+found.get("placement_evidence",[])))
                original["paid_ad_plan"]=found.get("paid_ad_plan") or original.get("paid_ad_plan")
                original["review_ad_evidence"]=merge_review_evidence(original.get("review_ad_evidence"),found.get("review_ad_evidence"))
            elif found:out["identity"]=found
            if out["identity"]:
                for row in direct_rows+identity:
                    u=urlsplit(row["url"])
                    exact=(u.netloc=="play.google.com" and u.path=="/store/apps/details" and parse_qs(u.query).get("id")==[ident]) or (is_ios and u.netloc=="apps.apple.com" and u.path.rstrip("/").endswith("/id"+ident))
                    if exact:
                        out["identity"]["website_links"]=merge_links(out["identity"].get("website_links"),store_links(row["_text"],article_key))
                        flags=store_signals(row["_text"])
                        from revenue_model import paid_ad_plan
                        plan=paid_ad_plan(row["_text"],out["identity"]["app"],row["url"],row.get("read_mode"))
                        if plan:out["identity"]["paid_ad_plan"]=plan
                        out["identity"]["iap_disclosed"]=bool(out["identity"].get("iap_disclosed") or flags.get("iap_disclosed"))
                        out["identity"].update(merge_ad_disclosure(out["identity"],{"ads_disclosed":store_badges(row["_text"])["ads_disclosed"],"store_read_mode":row.get("read_mode","search preview")}))
                        out["identity"].setdefault("product_features",{})["child_directed"]=bool(out["identity"].get("product_features",{}).get("child_directed") or flags.get("product_features",{}).get("child_directed"))
                        if not is_ios and row.get("read_mode") in {"page text","article extract"}:
                            out["identity"].update(official_localized_alias(row,out["identity"],ident))
                            out["identity"]["review_ad_evidence"]=merge_review_evidence(out["identity"].get("review_ad_evidence"),review_evidence(row["_text"],out["identity"]["publisher"],row["url"]))
            ag_metrics=((out.get("appgoblin") or {}).get("summaries",{}).get("summary",{}).get("metrics",{}))
            ag_mau=ag_metrics.get("Estimated monthly active users")
            ag_installs=ag_metrics.get("Estimated monthly installs")
            established=type(ag_mau) in (int,float) and type(ag_installs) in (int,float) and ag_mau>=25000 and ag_installs>0 and ag_mau/ag_installs>=10
            initial_features=(out["identity"] or {}).get("product_features",{})
            needs_update=established and not any(initial_features.get(k) for k in ("performance_update","stunt_update","content_update"))
            if (not out["identity"] or not out["identity"]["ads_disclosed"] or not out["identity"].get("iap_disclosed") or not any(initial_features.values()) or needs_update) and ((not is_ios and PACKAGE.fullmatch(ident)) or (is_ios and APP_ID.fullmatch(ident))) and hasattr(client,"fetch") and not direct_attempt and not getattr(client,"rate_limited",False) and not getattr(client,"blocked_status",None):
                out["searches"]+=1
                exact=(out["identity"] or {}).get("source") if is_ios else f"https://play.google.com/store/apps/details?id={ident}"
                if not exact:exact=f"https://apps.apple.com/us/app/id{ident}"
                try:
                    fetched=client.fetch(exact,"Official product name, developer account link, exact Contains ads and In-app purchases disclosures, and main product features (subscriptions, membership, free daily content, game mechanics, video, ad placement descriptions), plus exact What’s new release-note section in English from the listing.")
                    fetched_rows=source_rows(fetched,article=True)
                    verified=exact_listing(fetched_rows,ident)
                    if not verified and out["identity"]:
                        # The exact listing was already verified. A subsequent read may
                        # omit the developer link while still containing valid store details.
                        for candidate in fetched_rows:
                            u=urlsplit(candidate["url"])
                            if (u.netloc=="play.google.com" and u.path=="/store/apps/details" and parse_qs(u.query).get("id")==[ident]) or (is_ios and u.netloc=="apps.apple.com" and u.path.rstrip("/").endswith("/id"+ident)):
                                body=candidate["_text"]
                                from revenue_model import paid_ad_plan
                                verified={**out["identity"],**store_signals(body),
                                          "paid_ad_plan":paid_ad_plan(body,out["identity"]["app"],candidate["url"],candidate.get("read_mode")) or out["identity"].get("paid_ad_plan"),
                                          "website_links":merge_links(out["identity"].get("website_links"),store_links(body,article_key)),
                                          "review_ad_evidence":review_evidence(body,out["identity"]["publisher"],candidate["url"]) if not is_ios and candidate.get("read_mode") in {"page text","article extract"} else [],
                                          "ads_disclosed":store_badges(body)["ads_disclosed"],"ad_disclosure_mode":candidate.get("read_mode","article extract") if store_badges(body)["ads_disclosed"] else None,"store_read_mode":candidate.get("read_mode","article extract")}
                                break
                    if verified:
                        previous=out["identity"] or {}
                        out["identity"]={**previous,**verified,
                            **({k:previous[k] for k in ("app","publisher","source","platform","store_id","bundle_id","category") if k in previous} if is_ios else {}),
                            "official_sites":tuple(dict.fromkeys((*previous.get("official_sites",()),*verified.get("official_sites",())))),
                            "website_links":merge_links(previous.get("website_links"),verified.get("website_links")),
                            "placement_evidence":list(dict.fromkeys(previous.get("placement_evidence",[])+verified.get("placement_evidence",[]))),
                            "review_ad_evidence":merge_review_evidence(previous.get("review_ad_evidence"),verified.get("review_ad_evidence")),
                            "paid_ad_plan":verified.get("paid_ad_plan") or previous.get("paid_ad_plan"),
                            "listing_size":verified.get("listing_size") or previous.get("listing_size"),
                            "product_features":{k:bool(previous.get("product_features",{}).get(k) or verified.get("product_features",{}).get(k)) for k in set(previous.get("product_features",{}))|set(verified.get("product_features",{}))},
                            **merge_ad_disclosure(previous,verified),
                            "iap_disclosed":bool(previous.get("iap_disclosed") or verified.get("iap_disclosed"))}
                except (RuntimeError,ValueError) as err:
                    out["errors"].append(str(err))
            if out["identity"]:
                ag_name=((out.get("appgoblin") or {}).get("summaries",{}).get("summary",{}).get("app_name"))
                if ag_name and clean(clean_store_title(ag_name))==clean(out["identity"]["app"]):
                    out["identity"]["app"]=clean_store_title(ag_name)
            if not out["identity"] and is_id:
                return out
            if getattr(client,"rate_limited",False) or getattr(client,"blocked_status",None):
                return out
            name=out["identity"]["publisher"] if out["identity"] else ident
            app=(out["identity"] or {}).get("app",name)
            brand, company_alias=research_aliases(app,name)
            sites=(out["identity"] or {}).get("official_sites",())
            website_rows=[]
            website_context=[]
            def apply_facts(facts):
                i=out['identity']
                if facts['ads']:
                    i['website_ad_source']=facts['source'];i['website_ads_documented']=True
                if facts.get('ad_free_premium'):i['ad_free_premium_source']=facts['source']
                if facts['placements']:
                    i['placement_source']=facts['source'];i['placement_evidence']=list(dict.fromkeys(i.get('placement_evidence',[])+facts['placements']))
                if facts['iap']:i['iap_disclosed']=True
                if any(facts['features'].values()):
                    i['website_feature_source']=facts['source']
                    i['product_features']={k:bool(i.get('product_features',{}).get(k) or v) for k,v in facts['features'].items()}

            if out["identity"] and hasattr(client,"fetch") and hasattr(client,"fetch_articles") and not getattr(client,"rate_limited",False):
                i=out["identity"]
                seeds=i.get("website_links",[])
                # The official website is preferred. Support/privacy links are
                # fallback or complementary evidence, never broad crawl authority.
                preferred=[x for x in seeds if x['role']=="website"]
                fallback=[x for x in seeds if x['role']!="website"]
                chosen=(preferred[:2]+fallback[:1])[:3] if preferred else fallback[:2]
                if chosen:
                    out["research_lanes"].append("Store-linked publisher website")
                    found_links=[]
                    def site_read(batch,stage):
                        out["website_calls"]+=1
                        read_pairs=[]
                        try:
                            raw=client.fetch_articles([x['url'] for x in batch],f"Open actual publisher pages linked by the official store for {app} ({name}). Preserve visible markdown navigation links to the exact app, advertising, news, product, investor, FAQ and privacy pages; extract concrete ad-funded product, format, subscription and monetization facts, plus any exact-app product-wide no-ad policy and alternative funding model; preserve the full statement, and any dated exact-app current advertising priorities and constraints, and any official app end-of-service notice and effective date with its complete surrounding sentence. No personal data or inferred active SDKs.")
                            for r in source_rows(raw,article=True):
                                seed=match_seed(r['url'],batch,article_key)
                                if seed and len(r['_text'].strip())>=60 and len(read_pairs)<len(batch) and not any(q[1]['url']==seed['url'] for q in read_pairs):read_pairs.append((r,seed))
                        except (RuntimeError,ValueError,TypeError):
                            out['errors'].append("Store-linked website read unavailable; other research continues.")
                        read_keys={article_key(seed['url']) for _,seed in read_pairs}
                        for x in batch:
                            out['website_checks'].append({'url':x['url'],'role':x['role'],'stage':stage,'status':'Read' if article_key(x['url']) in read_keys else 'Unavailable'})
                        for row,seed in read_pairs:
                            website_rows.append(row)
                            if seed['role']=="website":
                                for url in navigation(row,seed,article_key,app):
                                    found_links.append({'url':url,'role':'website'})
                            notice=lifecycle_notice(row,i,True) if seed["role"]=="website" else None
                            if notice:website_context.append(notice)
                            facts=product_facts(row,app,ident,store_signals) if seed['role'] in {"website","support"} else None
                            if facts:
                                apply_facts(facts)
                                website_context.append({'source':row['url'],'title':row['title'],'date':row['date'],'kind':'Store-linked product page (verified scope)','scope':app,'exact_app':True,'monetization':False,'acquisition':False,'context_only':True,'read_mode':row['read_mode']})
                    site_read(chosen,'Store link')
                    tried={article_key(x['url']) for x in chosen}
                    follow=[x for x in merge_links(found_links) if article_key(x['url']) not in tried][:3]
                    if follow and available(3):site_read(follow,'Relevant website link')
                    # Never broaden trusted hosts from a shared privacy or support site.
                    sites=tuple(dict.fromkeys((*sites,*(urlsplit(x['url']).hostname for x in preferred))))
                    i['official_sites']=sites
            bookmarks=catalog_matches(app,name) if out["identity"] else []
            commercial_urls=[url for category,_,url,_,_ in bookmarks if category=="Publisher commercial pages"]
            reviewed_commercial={article_key(url) for url in commercial_urls}
            long_listing_label=len(name.split())>5
            if long_listing_label and len(brand)>=6 and clean(name).startswith(clean(brand)+" "):
                lookup_name=brand
            else:
                lookup_name=name
            def discover(objective, queries, reserve=1):
                # Record actual search attempts, not guarantees of coverage.
                if not available(reserve):return []
                o=objective.lower()
                lane=("Issuer/interim reports" if "quarterly earnings" in o or "interim results" in o or "legal parent's" in o else
                      "Parent ownership and partner/news" if "parent-company evidence" in o else
                      "Second-pass partner/news/reports" if "different original partner" in o else
                      "Partner cases and recent product news")
                if lane not in out["research_lanes"]:out["research_lanes"].append(lane)
                try:
                    out["searches"]+=1
                    localized=out.get("identity") or {}
                    # The current legal owner can differ from an older partner
                    # case's brand. A short title stem is a discovery-only alias
                    # if both package and official website label independently
                    # contain it; the subsequent article must still verify scope.
                    words=clean(localized.get("app","")).split()
                    if words and 3<=len(words[0])<=12 and ("case" in o or "monetization" in o):
                        stem=words[0]
                        labels=[(urlsplit(x.get("url","")).hostname or "").removeprefix("www.").split(".")[0] for x in localized.get("website_links",[]) if x.get("role")=="website"]
                        parts=localized.get("store_id","").lower().split(".")
                        if stem in parts and any(label in {stem,stem+"app",stem+"apps"} for label in labels):
                            queries=[f'"{stem}" "rewarded ads" site:admob.google.com/home/resources/']+list(queries)

                    # Search using the official self-name/legal label without
                    # treating it as independent exact case attribution.
                    if "case" in o or "monetization" in o:
                        queries=localized_discovery_queries(localized)+list(queries)
                    return source_rows(client.search(objective, list(dict.fromkeys(queries))))
                except RuntimeError as err:
                    out["errors"].append(str(err))
                    return []
            # Prioritize legally named operating companies before discretionary
            # case-study calls. A later rate limit should not starve a possible
            # parent-owned earnings lane. Exact official ownership proof only.
            legal_suffix=bool(re.search(r"\b(?:AB|SA|S\.A\.|GmbH|Ltd\.?|Limited|LLC|B\.V\.|AG|Pte\.? Ltd\.?)$",name,re.I))
            ownership_attempted=False
            if (deep and legal_suffix and out["identity"] and hasattr(client,"fetch_articles")
                    and not getattr(client,"rate_limited",False) and not getattr(client,"blocked_status",None)):
                ownership_attempted=True
                owner_rows=discover("Find official parent-company evidence naming the exact legal operating publisher, not a partner. Prefer an SEC exhibit of subsidiaries or the issuer's official dated statement.",
                    [f'"{clean(name)}" subsidiaries site:sec.gov/Archives/edgar/data/',
                     f'"{name}" "subsidiaries" site:sec.gov',
                     f'"{name}" parent company official ownership'],reserve=2)
                leads=[r for r in owner_rows if article_key(r["url"]) and ownership_lead(r,name,sites)]
                hints={m[1] for r in leads if (m:=re.search(r"/Archives/edgar/data/(\d+)/",r["url"],re.I))}
                if len(hints)==1:owner_cik_hint=next(iter(hints))
                if leads and available(2):
                    try:
                        lead=max(leads,key=lambda r:r.get("date") or "")
                        out["searches"]+=1
                        raw=client.fetch_articles([lead["url"]],"Read the official dated ownership proof. Identify the legal parent and the exact listed subsidiary; do not infer a relationship.")
                        for row in source_rows(raw,article=True):
                            if article_key(row["url"])!=article_key(lead["url"]):continue
                            proof=ownership_candidate(row,name,sites)
                            if proof and proof["verified"]:
                                out["parent_company"]=proof
                                break
                    except (RuntimeError,ValueError,TypeError):
                        out["errors"].append("Early ownership source could not be verified.")
            # For a paid/hybrid game with no current ad disclosure, start with
            # specific historical ad-design evidence, not generic acquisition cases.
            game_no_ads=bool(out["identity"] and "game" in str(out["identity"].get("category","")).lower()
                            and out["identity"].get("iap_disclosed") and not out["identity"].get("ads_disclosed"))
            if game_no_ads:
                initial_queries=[f'"{brand}" "rewarded" "ads" site:unity.com',
                    f'"{brand}" "ad monetisation" "{company_alias}"',
                    f'"{brand}" "ad monetization" "{company_alias}"']
                initial_objective="Find original first-party ad monetization announcement and official game monetization partner case study. Search narrowly for rewarded advertising and revenue; exclude acquisition and IAP-only articles."
            elif out["identity"] and not out["identity"].get("ads_disclosed") and sites:
                # For apps without a positive ad disclosure, explicitly search
                # first-party policy/funding statements at the same request cost.
                initial_queries=[f'"{brand}" in app ad monetization',f'"{company_alias}" ad revenue case study',
                    f'"{brand}" ("no ads" OR "no advertising" OR "never show ads") site:{sites[0]}',
                    f'"{brand}" ad model membership pricing FAQ site:{sites[0]}',f'"{brand}" app "end of service" shutdown official']
                initial_objective="Find original dated ad monetization cases or exact first-party product-wide no-ad policy and nonprofit/explicit funding model. Include official current membership and closure notices; no inference from absent ads."
            else:
                initial_queries=None;initial_objective=None
            hits=discover(initial_objective or "Find individual public articles for this exact app or publisher from a publisher, ad-tech partner, or measurement company. Prefer monetization case studies about ad demand, ad revenue, yield, rewarded ads or documented formats. Separate acquisition and payback studies, and look for LiveOps monetization or payer-segment offer case studies (these describe purchase strategy, not ad yield); also look for the publisher’s recent product launches or membership changes involving the exact app, or an official dated end-of-service announcement that supersedes monetization opportunities.",
                 initial_queries or [f'"{brand}" in app ad monetization',f'"{company_alias}" ad revenue case study',f'"{brand}" acquisition payback case study',f'"{brand}" LiveOps monetization player segment offers case study',f'"{brand}" app "end of service" shutdown official'])
            if not hits and out["identity"]:
                out["errors"].append("No case-study search results returned.")
            def collect(rows, verified=False):
                full_name=name.lower()
                known={x["source"] for x in out["evidence"]}
                for row in rows:
                    if row["url"] in known:
                        continue
                    if verified and len(row["_text"].strip()) < 100:
                        continue
                    notice=lifecycle_notice(row,out.get("identity"),verified)
                    if notice:
                        out["evidence"].append(notice)
                        continue
                    # On a successful read, match against article text as well as the heading.
                    hay=(row["title"]+" "+row["_text"]).lower()
                    norm=lambda s:" ".join(re.findall(r"\w+",s.lower()))
                    alias=norm(brand)
                    exact_name=f" {norm(full_name)} " in f" {norm(hay)} "
                    owner_alias=norm(company_alias)
                    title_words=norm(row["title"])
                    body_words=norm(row["_text"])
                    paired_alias=bool(len(alias)>=4 and len(owner_alias)>=5 and
                        all(f" {label} " in f" {title_words} " and f" {label} " in f" {body_words} " for label in {alias,owner_alias}) and
                        not re.search(r"\b"+re.escape(alias)+r"\s+(?:2|ii|sequel)\b",title_words))
                    exact_app=(len(alias)>8 or (len(alias)>=4 and exact_name) or paired_alias) and f" {alias} " in f" {norm(hay)} "
                    exact_brand=long_listing_label and lookup_name!=name and f" {clean(lookup_name)} " in f" {clean(row['title'])} "
                    key=article_key(row["url"])
                    if out["identity"] and key:
                        parent=out.get("parent_company") or {}
                        report=report_row(row,parent.get("name") or name,sites if not parent else (),verified=verified,expected_cik=parent.get("cik"),app_name=(out["identity"] or {}).get("app")) or report_row(row,name,sites,verified=verified,app_name=(out["identity"] or {}).get("app"))
                        if report:
                            if parent and report.get("scope")!=name:
                                report["ownership_source"]=parent["source"]
                            out["evidence"].append(report)
                            if len(out["evidence"])>=8:
                                break
                            continue
                    guarded_scope=anonymous_or_cross_channel_case(dict(title=row["title"],source=row["url"],partner_case=bool(key and host_matches(urlsplit(key).hostname,PARTNER_HOSTS)),read_mode=row["read_mode"],_text=row["_text"]),out.get("identity") or {}) if verified else None
                    if guarded_scope:
                        out["evidence"].append({"source":row["url"],"title":row["title"],"date":row["date"],
                            "kind":"Anonymous partner case; target publisher not documented" if guarded_scope=="anonymous" else "Historical cross-channel wrapper consolidation; app outcome unverified",
                            "scope":name,"exact_app":False,"monetization":False,"acquisition":False,"context_only":True,
                            "partner_case":True,"read_mode":row["read_mode"],"_text":row["_text"]})
                        if len(out["evidence"])>=8:break
                        continue
                    if web_acquisition_scope(row["_text"]) and out.get("identity") and (exact_app or PACKAGE.fullmatch(ident) and re.search(r"(?<![\w.])"+re.escape(ident)+r"(?![\w]|\.[\w])",row["_text"])):
                        out["evidence"].append({"source":row["url"],"title":row["title"],"date":row["date"],"kind":"Web-to-app conversion context; not app audience or ad yield","scope":name,"exact_app":False,"monetization":False,"acquisition":False,"context_only":True,"read_mode":row["read_mode"],"_text":row["_text"]})
                        continue
                    footnote_scope=footnote_banner_scope(dict(title=row["title"],source=row["url"],
                        partner_case=bool(key and host_matches(urlsplit(key).hostname,PARTNER_HOSTS)),read_mode=row["read_mode"],_text=row["_text"]),out["identity"] or {}) if verified else None
                    if footnote_scope:
                        exact=footnote_scope!="hold"
                        out["evidence"].append({"source":row["url"],"title":row["title"],"date":row["date"],
                            "kind":"Historical app-specific banner outcome (dataset note)" if exact else "Historical banner case: dataset note does not match exact app/platform",
                            "scope":(out["identity"] or {}).get("app",name) if exact else name,
                            "exact_app":exact,"monetization":exact,"acquisition":False,"context_only":not exact,
                            "partner_case":True,"footnote_banner_scope":footnote_scope,"read_mode":row["read_mode"],"_text":row["_text"]})
                        if len(out["evidence"])>=8:break
                        continue
                    metric_scope=portfolio_metric_scope(dict(title=row["title"],source=row["url"],
                        partner_case=bool(key and host_matches(urlsplit(key).hostname,PARTNER_HOSTS)),read_mode=row["read_mode"],_text=row["_text"]),out["identity"] or {},allow_preview=not verified)
                    if metric_scope:
                        out["evidence"].append({"source":row["url"],"title":row["title"],"date":row["date"],
                            "kind":"Historical publisher-level monetization; app-level attribution unverified" if verified else "Publisher-level monetization lead","scope":name,
                            "exact_app":False,"monetization":metric_scope!="hold","acquisition":False,"context_only":not verified or metric_scope=="hold",
                            "partner_case":True,"portfolio_metric_scope":metric_scope,"read_mode":row["read_mode"],"_text":row["_text"]})
                        if len(out["evidence"])>=8:break
                        continue
                    if key and host_matches(urlsplit(key).hostname,PARTNER_HOSTS) and out.get("identity"):
                        scope_proof=[]
                        scoped=multi_scope(out["identity"],row["title"],row["_text"],website_rows,ident,scope_proof)
                        if scoped is not None:
                            if verified or scoped:
                                out["evidence"].append({"source":row["url"],"title":row["title"],"date":row["date"],
                                    "kind":"Historical app-specific experiment (multi-app case)" if verified and scoped else "Multi-app case: verify app-level attribution or owner continuity",
                                    "scope":out["identity"]["app"] if verified and scoped else name,"exact_app":bool(verified and scoped),"monetization":bool(scoped),"acquisition":False,
                                    "partner_case":True,"context_only":not bool(verified and scoped),"read_mode":row["read_mode"],"_text":scoped if verified else row["_text"]})
                            if verified and scoped and scope_proof and len(out["evidence"])<8 and scope_proof[0] not in known:
                                out["evidence"].append({"source":scope_proof[0],"title":"Store-linked legal owner corroboration","date":None,"kind":"Ownership continuity corroboration only","scope":name,"exact_app":True,"monetization":False,"acquisition":False,"context_only":True,"read_mode":"page text"})
                            if len(out["evidence"])>=8:break
                            continue
                    host=urlsplit(key).hostname if key else ""
                    linked_outcome=bool(verified and row.get("read_mode")=="page text" and host_matches(host,PARTNER_HOSTS) and key and re.search(r"/(?:home/resources|resources|success-stories|case-stud(?:y|ies)|customer-stories)/[^/]+",urlsplit(key).path,re.I) and linked_app_outcome(out.get("identity") or {},row["_text"]))
                    if linked_outcome:exact_app=True
                    # An affirmative product-wide no-ad policy is a hold,
                    # even if historical cases/SDK estimates indicate scale.
                    from opportunity_reasoning import publisher_no_ads_policy
                    policy_row=publisher_no_ads_policy(row,out.get("identity") or {}) if verified and not host_matches(host,PARTNER_HOSTS) else None
                    if not verified and not host_matches(host,PARTNER_HOSTS):
                        # A matching excerpt is only a candidate for the bounded
                        # article-read slot. It cannot create a hold on its own.
                        candidate=publisher_no_ads_policy(dict(row,read_mode="article extract"),out.get("identity") or {})
                        if candidate:
                            out["evidence"].append({"source":row["url"],"title":row["title"],"date":row["date"],"kind":"Publisher no-ad policy lead","scope":brand,"exact_app":True,"monetization":False,"acquisition":False,"context_only":True,"read_mode":row["read_mode"],"_text":row["_text"]})
                            continue
                    if policy_row:
                        out["evidence"].append({"source":row["url"],"title":row["title"],"date":row["date"],
                            "kind":"Current publisher no-ad policy","scope":brand,
                            "exact_app":True,"monetization":False,"acquisition":False,
                            "first_party":True,"partner_case":False,"context_only":False,
                            "read_mode":row["read_mode"],"no_ads_policy":True,"_text":row["_text"]})
                        if len(out["evidence"])>=8:break
                        continue
                    if verified:
                        body_words=norm(row["_text"])
                        exact_label=any(len(label)>=4 and f" {label} " in f" {body_words} "
                                        for label in {norm(full_name), alias, norm(lookup_name)} if label)
                        if not exact_label and not (key and host_matches(urlsplit(key).hostname,PARTNER_HOSTS) and partner_named_app_case(out.get("identity") or {},row["title"],row["_text"],ident)):
                            continue
                    host=urlsplit(key).hostname if key else ""
                    supplier_constraint=(historical_supplier_constraint(out.get("identity") or {},row["title"],row["_text"])
                                         if host_matches(host,PARTNER_HOSTS) and key and (re.search(r"/(?:home/resources|resources|case-stud(?:y|ies)|success-stories|customer-stories)/[^/]+",urlsplit(key).path,re.I) or re.search(r"\bcase study\b",row["title"],re.I)) else None)
                    if supplier_constraint:
                        out["evidence"].append({"source":row["url"],"title":row["title"],"date":row["date"],
                            "kind":"Historical ad supplier restriction; current contract unverified" if verified else "Commercial restriction lead","scope":(out["identity"] or {}).get("app",brand),
                            "exact_app":True,"monetization":True,"acquisition":False,"partner_case":True,
                            "context_only":not verified,"read_mode":row["read_mode"],"supplier_constraint":supplier_constraint if verified else None,"_text":row["_text"]})
                        if len(out["evidence"])>=8:break
                        continue
                    privacy_hosts={urlsplit(link.get("url","")).hostname or "" for link in (out.get("identity") or {}).get("website_links",[]) if link.get("role")=="privacy"}
                    company_label=re.sub(r"[^a-z0-9]","",company_alias.lower())
                    corporate_host=bool(len(company_label)>=6 and host in privacy_hosts
                            and host.removeprefix("www.").split(".")[0]==company_label)
                    first_party=(key in reviewed_commercial and bool(key)
                                 or any(host==site or host.endswith("."+site) for site in sites) or corporate_host)
                    # A dated first-party exact-app commercial objective is a
                    # current timing signal even without a historical case study.
                    # Use the exact same conservative semantic checks as ranking.
                    from opportunity_reasoning import current_objectives, verified_publisher_host
                    objective_first_party=(verified_publisher_host(row["url"],out.get("identity") or {}) and not host_matches(host,PARTNER_HOSTS))
                    if verified and objective_first_party and exact_app and out.get("identity"):
                        objective_row={"source":row["url"],"title":row["title"],"date":row["date"],
                            "kind":"Current publisher monetization objective","scope":brand,
                            "exact_app":True,"monetization":True,"acquisition":False,
                            "first_party":True,"partner_case":False,"context_only":False,
                            "read_mode":row["read_mode"],"_text":row["_text"]}
                        if current_objectives(objective_row,out["identity"]):
                            out["evidence"].append(objective_row)
                            if len(out["evidence"])>=8:break
                            continue
                    # A verified publisher-domain preview with an explicit ad monetization
                    # headline deserves a bounded read even if the excerpt omits the
                    # format. It remains context-only until the article proves scope.
                    if (not verified and objective_first_party and exact_app and re.search(r"\b(?:ad moneti[sz]ation|advertising revenue|rewarded (?:videos?|ads?)|programmatic advertising|ad yield|ad-supported)\b",row["title"],re.I)):
                        out["evidence"].append({"source":row["url"],"title":row["title"],"date":row["date"],"kind":"Publisher monetization lead","scope":brand,"exact_app":True,"monetization":True,"acquisition":False,"first_party":True,"context_only":True,"read_mode":row["read_mode"],"_text":row["_text"]})
                        continue
                    # Historical ad design from a verified publisher's own article.
                    # Require exact game and an explicit opt-in rewarded implementation;
                    # general explanations/forecasts cannot establish a live placement.
                    content=row["_text"]
                    ad_design=(first_party and exact_app and bool(re.search(r"ad moneti[sz]ation|rewarded (?:video|ad)",row["title"]+" "+content,re.I))
                            and bool(re.search(r"rewarded (?:videos?|ads?)",content,re.I))
                            and (not verified or (bool(re.search(r"(?:decided to move forward with|implemented|introduced|launched|rolled out)\s+rewarded (?:videos?|ads?)",content,re.I))
                            and bool(re.search(r"opt[- ]in (?:design|ads?|experience)|freedom to choose",content,re.I)))))
                    if ad_design and verified:
                        out["evidence"].append({"source":row["url"],"title":row["title"],"date":row["date"],"kind":"Historical publisher ad design", "scope":brand,"exact_app":True,"monetization":False,"acquisition":False,"historical_ad_design":"rewarded_opt_in","context_only":False,"read_mode":row["read_mode"],"_text":content})
                        continue
                    if ad_design:
                        out["evidence"].append({"source":row["url"],"title":row["title"],"date":row["date"],"kind":"Publisher ad-design lead","scope":brand,"exact_app":True,"monetization":True,"acquisition":False,"partner_case":True,"context_only":True,"read_mode":row["read_mode"],"_text":content})
                        continue
                    if first_party and out['identity'] and key:
                        app_label=out['identity']['app']
                        facts=product_facts(row,app_label,ident,store_signals)
                        if facts and (facts['ads'] or facts.get('ad_free_premium') or facts['placements']):
                            if verified:apply_facts(facts)
                            out['evidence'].append({'source':row['url'],'title':row['title'],'date':row['date'],'kind':'Publisher-documented ad model' if verified else 'Publisher ad-model lead','scope':app_label,'exact_app':True,'monetization':False,'acquisition':False,'product_doc':True,'context_only':not verified,'read_mode':row.get('read_mode'),'_text':row['_text']})
                            if len(out['evidence'])>=8:break
                            continue
                    if (first_party and out["identity"] and not out["identity"]["ads_disclosed"]
                            and re.search(r"sponsor|advertising|for.business|brand.partners",
                                          row["title"]+" "+urlsplit(key).path,re.I)):
                        offer=sponsorship_offer(row["_text"]) if verified else None
                        if offer or not verified:
                            out["evidence"].append({"source":row["url"],"title":row["title"],"date":row["date"],
                                "kind":"Publisher-documented sponsorship" if offer else "Sponsorship lead",
                                "scope":brand,"exact_app":False,"monetization":False,"acquisition":False,
                                "commercial_offer":offer,"read_mode":row.get("read_mode"),
                                "context_only":not verified,"_text":row["_text"]})
                            if len(out["evidence"])>=8:
                                break
                            continue
                    compact_case=bool(verified and host_matches(host,PARTNER_HOSTS) and (exact_store_brand_case(out["identity"] or {},row["title"],row["_text"],ident) or partner_named_app_case(out["identity"] or {},row["title"],row["_text"],ident)))
                    # Publisher-headed segmentation cases can summarize results
                    # before mentioning the exact title in the article. Queue
                    # a bounded read, but never promote a snippet as evidence.
                    segmentation_lead=bool(not verified and host_matches(host,PARTNER_HOSTS)
                        and len(owner_alias)>=6 and f" {owner_alias} " in f" {title_words} "
                        and len(alias)>=7 and f" {alias} " in f" {body_words} "
                        and not re.search(r"\b"+re.escape(alias)+r"\s+(?:2|ii|sequel|pro|lite|premium)\b",body_words)
                        and re.search(r"\b(?:smart|predictive) segmentation\b",row["title"],re.I)
                        and re.search(r"\b(?:mediation|rewarded|ads?)\b",row["title"],re.I)
                        and re.search(r"\b(?:app|ad|overall|total) revenue\b",row["title"],re.I))
                    owner_named_preview=bool(not verified and host_matches(host,PARTNER_HOSTS)
                        and (segmentation_lead or partner_named_app_case(out["identity"] or {},row["title"],row["_text"],ident) or linked_case_lead(out["identity"] or {},row["title"],row["_text"])))
                    if not (exact_name or exact_app or exact_brand or compact_case or owner_named_preview):
                        continue
                    if key and out["identity"]:
                        update=news_row(row,name,(out["identity"] or {}).get("app",name),sites,verified,support_links=(out["identity"] or {}).get("website_links",[]))
                        if update:
                            out["evidence"].append(update)
                            if len(out["evidence"])>=8:break
                            continue
                    case=bool(re.search(r"case stud(?:y|ies)|success stor(?:y|ies)|\/case[-_]?stud|\/case/",row["title"]+" "+row["url"],re.I))
                    title_entity=linked_outcome or f" {clean(lookup_name)} " in f" {clean(row['title'])} " or f" {clean(brand)} " in f" {clean(row['title'])} " or paired_alias or compact_case or owner_named_preview
                    title_outcome=bool(re.search(r"fill rates?|CPMs?|ad revenue|ad monetization|app[- ]open revenue|arpdau|ad earnings",row["title"],re.I))
                    owner_ad_case_title=bool(title_entity and host_matches(host,PARTNER_HOSTS) and re.search(r"\b(?:total|overall|combined) revenue\b",row["title"],re.I) and re.search(r"\b(?:rewarded|app[- ]open|interstitial|banner|native) (?:video )?ads?\b",row["title"],re.I))
                    rankings=bool(re.search(r"top grossing|top \d+|leaderboard|rankings",row["title"],re.I))
                    liveops_hint=bool(re.search(r"\b(?:liveops|live ops|monetization campaigns|player segments|segmented offers)\b",row["title"]+" "+row["_text"],re.I))
                    if title_entity and (first_party or host_matches(host,PARTNER_HOSTS)) and re.search(r"\b(?:ad revenue|ad monetization|ad yield|eCPM|fill rates?|ad demand)\b",row["_text"],re.I):
                        case=True
                    official_resource=bool(host_matches(host,PARTNER_HOSTS) and key and re.search(r"/(?:home/resources|success-stories|case-stud(?:y|ies)|customer-stories)/[^/]+",urlsplit(key).path,re.I))
                    if verified and official_resource and (compact_case or exact_app) and (hybrid_ad_revenue_outcome(row["_text"]) or mediation_quality_outcome(row["_text"]) or controlled_predicted_segmentation(row["_text"],(out["identity"] or {}).get("app",""))):
                        case=True
                    sdk_performance=bool(verified and official_resource and compact_case and sdk_performance_migration(row["_text"],(out["identity"] or {}).get("app","")))
                    if sdk_performance:case=True
                    if official_resource and exact_app and re.search(r"\b(?:Ad Revenue|eCPM|ad monetization|banner ad placements?|interstitials?|ad mediation|rewarded ads?)\b",row["_text"],re.I) and re.search(r"\b(?:results|approach|solution|challenge|success story|case study)\b",row["_text"],re.I):
                        case=True
                    case=case or owner_named_preview or owner_ad_case_title or (title_entity and liveops_hint and exact_app) or (title_entity and title_outcome and not rankings) or (
                        title_entity and host_matches(host,PARTNER_HOSTS) and bool(re.search(r"ad revenue|fill rates?|monetization|eCPM|ad earnings|advertising revenue|app[- ]open revenue|arpdau",row["_text"],re.I)))
                    if not case or rankings or u_is_index(row["url"],row["title"]):
                        funding=bool(re.search(r"\b(?:funding round|series [abc] funding|raises .{0,50} funding|raised .{0,50} funding|seed funding)\b",row["title"],re.I))
                        if funding and title_entity and not rankings and len(out["evidence"])<8:
                            out["evidence"].append({"source":row["url"],"title":row["title"],"date":row["date"],"kind":"Funding lead: verify with the company or investor","scope":lookup_name,"exact_app":False,"monetization":False,"acquisition":False,"context_only":True})
                        continue
                    acquisition=bool(re.search(r"user acquisition|\bROAS\b|cost[ -]per[ -]install|on.device installs|app installs|retargeting|install volume|user growth",row["title"]+" "+row["_text"],re.I))
                    yield_signal=bool(re.search(r"ad revenue|\barpdau\b|ad fill|\becpm\b|in.app ad monetization|\bCPMs?\b|fill rates?|app[- ]open revenue|ad earnings",row["title"]+" "+row["_text"],re.I))
                    if segmentation_lead:yield_signal=True
                    verified_format_scope=False
                    if verified:
                        # Generic "success story" or marketing copy doesn't document an intervention.
                        # Only promote retrieved outcomes that describe actual ad yield or paid
                        # acquisition mechanics/results, rather than navigation labels or installs alone.
                        article_body=re.sub(r"(?m)^\s*(?:[-*]\s*)?\[[^\n\]]+\]\([^\n)]+\)\s*$","",row["_text"])
                        acquisition=bool(acquisition and re.search(
                            r"\broas\b|\bpayback\b|paid acquisition|cost[ -]per[ -]install|"
                            r"acquisition campaigns?|retargeting campaigns?|re.engagement campaigns?|"
                            r"profitably scale|\bad spend\b|acquisition costs?",article_body,re.I))
                        yield_signal=bool(yield_signal and re.search(
                            r"\b(?:ad (?:revenue|fill|earnings)|eCPM|(?:ad )?ARPDAU|CPMs?|fill rates?|app[- ]open revenue)\b",article_body,re.I)
                            and re.search(r"\b(?:grew|increas\w+|improv\w+|higher|lift\w*|boost\w*|doubl\w*|tripl\w*|"
                                          r"reported|earn\w*|test\w*|generat\w+)\b",article_body,re.I)
                            and re.search(r"\b(?:bidding|mediat\w+|auction\w*|rewarded|interstitials?|"
                                          r"banners?|native (?:ads?|video|formats?|MREC)|MREC|app[- ]open|in.app ads?|ad placements?|ad demand|fill rates?)\b",article_body,re.I))
                    if verified and title_entity and (first_party or host_matches(host,PARTNER_HOSTS)):
                        verified_format_scope=verified_format_case_scope(brand,name,row["title"],article_body)
                        service_case=bool(exact_app and host_matches(host,PARTNER_HOSTS) and any(c[0] in {"Historical rewarded connectivity access","Historical separate rewarded-video auction test","Historical controlled non-payer rewarded rollout","Historical controlled predicted-purchaser segmentation"} for c in action_candidates({"source":row["url"],"title":row["title"],"partner_case":True,"exact_app":True,"monetization":True,"read_mode":row["read_mode"],"_text":article_body},(out["identity"] or {}).get("app",name))))
                        if verified_format_scope or service_case or (exact_app and implemented_format_evidence(article_body)) or ((compact_case or exact_app) and (hybrid_ad_revenue_outcome(article_body) or mediation_quality_outcome(article_body))):
                            yield_signal=True
                    if sdk_performance:
                        # Ignore related-resource headlines when assigning a
                        # revenue outcome; leave truly mixed cases to the
                        # existing evidence-ranking path.
                        main_body=re.split(r"(?im)^\s*#{0,6}\s*(?:Related resources|Related case studies|Related stories)\s*$",article_body,maxsplit=1)[0]
                        actual_yield=bool(re.search(r"\b(?:ad revenue|ARPDAU|eCPM|ad earnings)\b[^.!?]{0,70}\b(?:grew|increased|improved|rose|lift|uplift)\b|\b(?:grew|increased|improved|rose|lift|uplift)\b[^.!?]{0,70}\b(?:ad revenue|ARPDAU|eCPM|ad earnings)\b",main_body,re.I))
                        if actual_yield and yield_signal:sdk_performance=False
                        else:yield_signal=False
                    liveops_signal=bool(exact_app and liveops_hint and re.search(r"\b(?:paying|payers?)\b",row["_text"],re.I)
                        and re.search(r"\b(?:non[- ]paying|non[- ]payers?|free players)\b",row["_text"],re.I)
                        and re.search(r"\b(?:segments?|segmented|segmentation|targeted offers|tailored offers)\b",row["_text"],re.I)
                        and re.search(r"\b(?:offers?|campaigns?|events?|bundles?)\b",row["_text"],re.I))
                    kind="Historical ad-SDK performance case (not revenue)" if sdk_performance else "Historical LiveOps case: payer segments" if liveops_signal else "Mixed: acquisition and monetization signals" if acquisition and yield_signal else "Potential monetization case" if yield_signal else "Acquisition case" if acquisition else "Case study: scope unverified"
                    app=(out["identity"] or {}).get("app", name)
                    full_app=clean(app)
                    named_app_scope=len(full_app)>=5 and f" {full_app} " in f" {clean(hay)} " or bool(verified and paired_alias and host_matches(host,PARTNER_HOSTS))
                    short_app=app.split(":")[0].split("™")[0].split("®")[0].strip()
                    in_title=len(clean(short_app))>=8 and f" {clean(short_app)} " in f" {clean(row['title'])} "
                    # Short store branding can be accepted for a historical partner case
                    # only when the original publisher and app both appear in the read.
                    body_words=norm(row["_text"])
                    strong_short=bool(verified and host_matches(host,PARTNER_HOSTS) and (
                        (len(alias)>=5 and f" {alias} " in f" {body_words} "
                        and (f" {norm(company_alias)} " in f" {body_words} " or case_matches_app_descriptor(app,row["title"],row["_text"],ident))
                        and not re.search(r"\b"+re.escape(alias)+r"\s+(?:2|ii|sequel)\b",body_words))
                        or co_branded_app_case(out["identity"] or {},row["title"],row["_text"])
                        or corroborated_short_app_case(out["identity"] or {},row["title"],row["_text"],ident)
                        or exact_store_brand_case(out["identity"] or {},row["title"],row["_text"],ident)
                        or partner_named_app_case(out["identity"] or {},row["title"],row["_text"],ident)))
                    # A short brand can identify a native SDK case only when the exact
                    # store brand also matches the owner and the brand is the actor.
                    native_short=bool(verified and host_matches(host,PARTNER_HOSTS)
                        and 3<=len(clean(app))<=12 and clean(app)==clean((out["identity"] or {}).get("publisher",""))
                        and re.search(r"\bin[- ]app (?:monetization|bidding|inventory)\b",row["title"],re.I)
                        and re.search(r"(?<!\w)"+re.escape(app)+r"\s+(?:integrated|implemented|adopted|rolled out)\b[^.!?]{0,100}\bSDK\b",article_body,re.I)
                        and re.search(r"\b(?:Android and iOS|iOS and Android) apps?\b",article_body,re.I))
                    app_exact=linked_outcome or named_app_scope or native_short
                    # Flagship brand stories can cover multiple distinct products. A
                    # shared company/domain or generic feature does not establish
                    # the target variant. Preserve a case as context if the
                    # distinctive store descriptor is absent.
                    if (verified and host_matches(host,PARTNER_HOSTS) and short_app!=app
                            and in_title and re.search(r"\bflagship (?:app|application|product|game)\b",article_body,re.I)
                            and not linked_outcome and not case_matches_app_descriptor(app,row["title"],article_body,ident)
                            and not re.search(r"(?<!\w)"+re.escape(app)+r"(?!\w)",article_body,re.I)):
                        out["evidence"].append({"source":row["url"],"title":row["title"],"date":row["date"],
                            "kind":"Flagship brand case; target app not verified","scope":lookup_name,
                            "exact_app":False,"monetization":False,"acquisition":False,"context_only":True,
                            "partner_case":True,"read_mode":row["read_mode"],"_text":row["_text"]})
                        if len(out["evidence"])>=8:break
                        continue
                    scope=brand if app_exact or strong_short or liveops_signal or (in_title and acquisition and not yield_signal) else lookup_name
                    if verified and publisher_title_collision(dict(title=row["title"],source=row["url"],
                        partner_case=host_matches(host,PARTNER_HOSTS),read_mode=row["read_mode"],_text=article_body),out["identity"] or {}):
                        out["evidence"].append({"source":row["url"],"title":row["title"],"date":row["date"],
                            "kind":"Publisher case about another title; not target-app evidence","scope":lookup_name,
                            "exact_app":False,"monetization":False,"acquisition":False,"context_only":True,
                            "partner_case":True,"read_mode":row["read_mode"],"_text":row["_text"]})
                        continue
                    if verified and host_matches(host,PARTNER_HOSTS) and not (app_exact or strong_short or liveops_signal):
                        from case_actions import publisher_screen_rule_case
                        if publisher_screen_rule_case(dict(title=row["title"],source=row["url"],exact_app=False,
                            partner_case=True,monetization=True,read_mode=row["read_mode"],_text=article_body),out["identity"] or {}):
                            yield_signal=True
                            kind="Potential monetization case"
                    if verified:
                        kind=kind.replace("Potential monetization case","Historical monetization case").replace("Mixed: acquisition and monetization signals","Historical case: acquisition and monetization")
                    channel_scope=app_channel_scope(dict(title=row["title"],partner_case=host_matches(host,PARTNER_HOSTS),read_mode=row["read_mode"],_text=row["_text"]),out["identity"] or {})
                    if channel_scope:
                        out["evidence"].append({"source":row["url"],"title":row["title"],"date":row["date"],"kind":("Other platform result; target-platform rollout not verified" if channel_scope=="other_platform_complete_target_planned" else "Web or mixed-channel case: native outcome not verified"),"scope":lookup_name,"exact_app":False,"monetization":False,"acquisition":False,"context_only":True,"partner_case":True,"read_mode":row["read_mode"],"_text":row["_text"]})
                        continue
                    portfolio_only=explicit_shared_brand_portfolio(dict(partner_case=host_matches(host,PARTNER_HOSTS),read_mode=row["read_mode"],_text=row["_text"],linked_app_outcome=linked_outcome),out["identity"] or {})
                    # Explicit deal revenue can be seller-side even when no CPM
                    # or mediation vocabulary appears; exact scope remains required.
                    if verified and not portfolio_only and scoped_revenue_route(dict(partner_case=host_matches(host,PARTNER_HOSTS),
                            exact_app=bool(app_exact or strong_short),read_mode=row["read_mode"],_text=article_body),app):
                        yield_signal=True
                        kind="Historical monetization case" if not acquisition else "Historical case: acquisition and monetization"
                    if portfolio_only and yield_signal:
                        kind="Historical monetization case: publisher portfolio only"
                    out["evidence"].append({"source":row["url"],"title":row["title"],"date":row["date"],"kind":kind,
                        "scope":lookup_name if portfolio_only else scope,"exact_app":not portfolio_only and bool(app_exact or strong_short or sdk_performance or (exact_app and liveops_signal)),"linked_app_outcome":linked_outcome,"outcome_only_scope":bool(linked_outcome and (not (named_app_scope or strong_short) or f" {alias} " not in f" {title_words} ")),"verified_format_scope":verified_format_scope,"sdk_performance":sdk_performance,"partner_case":host_matches(host,PARTNER_HOSTS),"first_party":bool(objective_first_party),"monetization":yield_signal,"acquisition":acquisition,"liveops_signal":liveops_signal,"liveops_hint":liveops_hint,
                        "read_mode":row.get("read_mode","search preview"),"context_only":verified and not (yield_signal or acquisition or liveops_signal or sdk_performance),"_text":row["_text"]})
                    if len(out["evidence"])>=8:
                        break
            collect(hits)
            if deep and out["identity"] and hasattr(client,"fetch_articles") and not getattr(client,"rate_limited",False):
                prev=out["evidence"];out["evidence"]=[]
                collect(discover("Find original ad-tech vendor case studies for this exact app, especially its documented ad formats, ad monetization, app-open, native, rewarded placements, payer segmentation and ad yield. Prefer primary Google AdMob, Unity LevelPlay, InMobi, Liftoff Monetize and Digital Turbine publisher monetization case libraries over acquisition or generic revenue articles. Distinguish offerwalls from rewarded video and preserve the actual format. Also look for a case about the exact developer’s game portfolio even if the individual title is not mentioned; keep its scope at publisher level.",partner_queries(app,name)))
                targeted=out["evidence"];out["evidence"]=[]
                seen=set()
                for item in sorted(targeted+prev,key=lambda x:(bool(x.get("lifecycle_lead")),x.get("kind") in {"Publisher no-ad policy lead","Publisher ad-design lead","Publisher monetization lead"},bool(x.get("partner_case") and (x.get("monetization") or x.get("sdk_performance"))),bool(x.get("monetization") or x.get("sdk_performance")),bool(x.get("exact_app"))),reverse=True):
                    if item["source"] not in seen:
                        out["evidence"].append(item);seen.add(item["source"])
                out["evidence"]=out["evidence"][:8]
                out["research_lanes"].append("Focused primary ad-tech partner research")
            if out["identity"] and out["searches"] < RESEARCH_CALLS-1:
                report_hits=discover("Find official quarterly earnings results, shareholder updates, investor-relations reports or SEC 10-Q filings of this exact publisher. Prefer recent documents describing advertising revenue, demand, programmatic volume, new ad-supported products, or the exact game's sustained operating performance and lifecycle. Include international stock exchange interim reports (HKEX, SGX, ASX). Keep results specifically tied to the legal issuer; also seek ad monetization case studies if no report exists.",
                    report_queries((out.get("parent_company") or {}).get("name") or name,brand))
                # Put matched report leads first; retain case study leads within budget.
                old_evidence=out["evidence"]
                out["evidence"]=[]
                collect(report_hits)
                fresh=out["evidence"]
                combined=fresh+old_evidence
                seen=set();out["evidence"]=[]
                for row in sorted(combined,key=lambda x:(bool(x.get("lifecycle_lead")),bool(x.get("business_report"))),reverse=True):
                    if row["source"] not in seen:
                        out["evidence"].append(row);seen.add(row["source"])
                reports=[x for x in out["evidence"] if x.get("business_report")]
                ordinary=[x for x in out["evidence"] if not x.get("business_report")]
                out["evidence"]=(sorted(reports,key=lambda r:(r.get("preview_relevant",False),r.get("date") or ""),reverse=True)[:3]+ordinary)[:8]
            # Keep report formats separate from generic ad-tech searching. A
            # broad mixed query can rank articles above non-US exchange reports.
            # Prefer a parent lookup first when the store lists an explicit
            # operating-company legal suffix; otherwise run the interim lane.
            if (out["identity"] and hasattr(client,"fetch_articles") and not legal_suffix
                    and not any(x.get("business_report") and x.get("preview_relevant") for x in out["evidence"])
                    and out["searches"]<DEEP_RESEARCH_CALLS-2 and not getattr(client,"rate_limited",False)):
                year=date.today().year
                interim_hits=discover("Find the issuer's latest interim results or half-year report and exact app business review. Prefer direct HKEX PDF or investor relations links. Find statements about long-term app operations rather than advertising costs.",
                    [f'"{name}" {year} interim results site:hkexnews.hk',
                     f'"{name}" "{brand}" {year} interim report',
                     f'"{name}" "{year} interim report" long-term operational performance {brand}'])
                # Previews serve only as candidates, even with a precise source title.
                collect(interim_hits)
            # If the listed legal publisher has no relevant report, investigate a
            # possible parent from an exact official ownership exhibit, and search
            # partner archives/news separately. A search preview never verifies ownership.
            if (out["identity"] and hasattr(client,"fetch_articles") and not ownership_attempted and not getattr(client,"rate_limited",False)
                  and not any(x.get("business_report") or x.get("monetization") or x.get("news_lead") for x in out["evidence"])
                  and out["searches"]<DEEP_RESEARCH_CALLS-2):
                deeper=discover("Find authoritative parent-company evidence for the listed legal publisher, and original ad-tech partner monetization case studies or recent publisher news about ad revenue, demand, rewarded ads, ad-supported tiers. Prefer an SEC exhibit listing the exact subsidiary when available; never infer ownership from brand similarity.",
                    [f'"{name}" "subsidiaries" "exhibit 21" site:sec.gov',f'"{name}" parent company subsidiary',
                     f'"{company_alias}" "subsidiary" site:sec.gov',
                     f'"{name}" "exhibit 21.1" site:sec.gov/Archives/edgar/data/'])
                collect(deeper)
                leads=[r for r in deeper if article_key(r["url"]) and ownership_lead(r,name,sites)]
                if leads and out["searches"]<DEEP_RESEARCH_CALLS-2 and available(1):
                    lead=max(leads,key=lambda r:r.get("date") or "")
                    try:
                        out["searches"]+=1
                        raw=client.fetch_articles([lead["url"]],
                            "Read this exact official ownership source. Extract the current dated list of subsidiaries including the exact operating publisher and the named legal parent, or the explicit subsidiary-of statement. Do not infer ownership.")
                        for row in source_rows(raw,article=True):
                            if article_key(row["url"])!=article_key(lead["url"]):continue
                            parent=ownership_candidate(row,name,sites)
                            if parent and parent["verified"]:
                                out["parent_company"]=parent
                                break
                    except (RuntimeError,ValueError,TypeError):
                        out["errors"].append("Ownership source could not be verified.")
                    parent=out.get("parent_company")
                    if parent and out["searches"]<DEEP_RESEARCH_CALLS-1 and not getattr(client,"rate_limited",False):
                        qs=report_queries(parent["name"],brand)
                        if parent.get("cik"):
                            qs.insert(0,f'"{parent["name"]}" {date.today().year} advertising revenue ad-supported results site:sec.gov/Archives/edgar/data/{parent["cik"]}')
                        collect(discover("Find the verified legal parent's latest earnings or shareholder reports with advertising and ad-supported revenue results. Prefer SEC filings or the issuer’s own investor-relations pages. These are consolidated signals, not app performance.",qs[:5]))
            if hasattr(client,"fetch_articles") and (out["searches"] < DEEP_RESEARCH_CALLS or economical) and available():
                preview=out["evidence"][:]
                out["evidence"]=[]
                from_catalog=[url for category,_,url,_,_ in catalog_matches(app,name)
                              if category=="Publisher case studies"] if out["identity"] else []
                article_urls=select_article_urls(preview,from_catalog)
                # A narrowly focused read avoids dropping the opt-in design
                # details when unrelated acquisition pages share one fetch.
                # It replaces the first general batch, not an extra request.
                design_lead=next((r for r in preview if r.get("kind")=="Publisher ad-design lead"),None)
                design_focus=bool(game_no_ads and design_lead and not any(r.get("business_report") or r.get("lifecycle_lead") for r in preview))
                if design_focus:article_urls=[design_lead["source"]]
                article_stats=out["article_check"]
                article_stats["attempted"]=len(article_urls)
                if article_urls:
                    read=[]
                    try:
                        out["searches"]+=1
                        response=client.fetch_articles(article_urls,
                          f"Read the exact publisher article for {app}. Preserve the actual previously implemented rewarded ad format, the player's opt-in choice and feedback, and exact named app. Do not infer current ads, financial results or current mediation." if design_focus else
                          f"Read the actual source for listed publisher {name} and exact target app {app} (base title {brand}); distinguish similarly named sequels and other portfolio titles. Extract the specific sentence naming the target app and its operating performance in a business review, or ad monetization evidence. For a LiveOps case, preserve exact player-paying-status segmentation, offer strategy, events, and the app name; do not treat IAP results as ad yield. For an ad segmentation experiment, preserve whether purchase eligibility was predicted or known, the randomized comparison and control, unchanged placements/design, format, and whether audience growth contributed to total revenue. Do not conflate prior migration with an experimental comparison. For rewarded retention comparisons distinguish self-selected ad viewers from randomly assigned arms, and impression share from impression growth; retain exact named completed ad intervention and documented collection placement with its app scope. For first-party historical ad design, preserve the precise implemented ad format, explicit opt-in design and player feedback even if no numeric ad outcomes are disclosed. Include the issuer's heading and period. Read recent verified product or ad-format announcements, or the relevant section of an earnings release or PDF. Extract title, reporting period/date, correct issuer, named publisher/app, and the exact commercial evidence (advertising revenue direction, premium or open programmatic volume, demand, ad formats, or historical case-study outcome). Preserve the actual sentence documenting an executed ad format or integration (including specific native MREC, banner floor-price tests, native video, outstream, interstitial or rewarded formats, offerwalls distinct from rewarded video, bidder-pool expansion, bidding and waterfall, or ad-free benefits) and nearby audience UX, performance/retention or revenue context, even if a numeric outcome is unavailable. Preserve metric labels, reference numbers and the corresponding dataset footnotes (exact title, platform, reporting period) as printed. Preserve the main-text sentences and any actual inline official app-store links in those sentences, not navigation or search snippets. Distinguish explicit portfolio-level strategy from app-specific evidence and proposed future formats. If an interim report explicitly describes the exact game’s sustained long-term operations, preserve that sentence and reporting period; never confuse a sequel with the original. For official lifecycle notices preserve the exact target app heading and complete sentence specifying end-of-service effective date. Do not infer current app performance.")
                        allowed={article_key(url) for url in article_urls}
                        seen=set()
                        for row in source_rows(response,article=True):
                            key=article_key(row["url"])
                            if key in allowed and key not in seen and len(row["_text"].strip())>=100:
                                read.append(row)
                                seen.add(key)
                        article_stats["read"]=len(read)
                        collect(read,verified=True)
                    except (RuntimeError,ValueError,TypeError) as err:
                        out["errors"].append("Article reading unavailable. Draft uses other evidence only.")
                    accepted={article_key(x["source"]) for x in out["evidence"] if not x.get("context_only")}
                    fetched={article_key(r["url"]) for r in read}
                    article_stats["matched"]=len(accepted)
                    out["article_results"]=[{"url":url,"status":
                        "Matched article evidence" if article_key(url) in accepted else
                        "Read; no supported claim for this app or publisher" if article_key(url) in fetched else
                        "Article text unavailable"} for url in article_urls]
                if (out["identity"] and out["searches"]<=DEEP_RESEARCH_CALLS-2 and not getattr(client,"rate_limited",False)
                     and available(1)
                     and not any(not x.get("context_only") and (x.get("monetization") or x.get("business_signal") or x.get("news_signal") or x.get("liveops_signal")) for x in out["evidence"])):
                    existing=out["evidence"];out["evidence"]=[]
                    collect(discover("Find a different original partner case study, official publisher ad monetization announcement, or recent shareholder letter with explicit advertising results. Exclude generic acquisition and previously read sources.",
                         [f'"{brand}" advertising revenue fill rate case study',f'"{name}" ad monetization site:admob.google.com',
                          f'"{brand}" LiveOps payer segmentation monetization case study',f'"{brand}" publisher ad-supported programmatic recent news',
                          f'"{name}" "{brand}" interim report long term game operations site:hkexnews.hk']))
                    new_preview=out["evidence"];out["evidence"]=existing
                    tried={article_key(x) for x in article_urls}
                    retry=[u for u in select_article_urls(new_preview,[]) if article_key(u) not in tried][:2]
                    if retry and available():
                        try:
                            out["searches"]+=1
                            response=client.fetch_articles(retry,f"Read the precise source for {name} and exact app {app} ({brand}), not a sequel. Retrieve the issuer's title, date, period and exact relevant section on ad outcomes, explicit sequential versus year-over-year change, recent monetization launch or ad-free product changes, exact LiveOps offer segmentation by paying status, or the original app's long-term lifecycle and performance.")
                            allowed={article_key(u) for u in retry}
                            reread=[r for r in source_rows(response,article=True) if article_key(r["url"]) in allowed and len(r["_text"].strip())>=100]
                            collect(reread,verified=True)
                            accepted={article_key(x["source"]) for x in out["evidence"] if not x.get("context_only")}
                            fetched={article_key(x["url"]) for x in reread}
                            article_stats["attempted"]+=len(retry)
                            article_stats["read"]+=len(fetched)
                            article_stats["matched"]=len(accepted)
                            out["article_results"].extend({"url":u,"status":"Matched article evidence" if article_key(u) in accepted else "Read; no supported claim for this app or publisher" if article_key(u) in fetched else "Article text unavailable"} for u in retry)
                        except (RuntimeError,ValueError,TypeError):
                            out["errors"].append("Second-pass article read unavailable.")
                collected={article_key(x["source"]) for x in out["evidence"]}
                for row in preview:
                    key=article_key(row["source"])
                    if key not in collected and len(out["evidence"])<8:
                        row.update(context_only=True,read_mode="search preview only")
                        row["kind"]="Unverified lead: not used in the opener"
                        out["evidence"].append(row)
                        collected.add(key)
            if deep and out["identity"] and hasattr(client,"fetch_articles") and not getattr(client,"rate_limited",False):
                # Independent lanes run even when an earlier case/report matched. This
                # prevents a decent first result from starving stronger evidence.
                existing=out["evidence"][:]
                tried={article_key(row["url"]) for row in out["article_results"]}
                candidates=[row for row in existing if row.get("context_only")]
                parent=(out.get("parent_company") or {}).get("name") or name
                if not out.get("parent_company") and not ownership_attempted and out["searches"]<EXTENDED_RESEARCH_CALLS-5:
                    owner_rows=discover("Find explicit official publisher parent-company evidence or acquisition ownership, not partnerships. Use exact registered company and official source.",
                        [f'"{name}" parent company subsidiary "{brand}"',f'"{company_alias}" "subsidiary of" site:sec.gov',f'"{name}" "subsidiaries" "exhibit 21" site:sec.gov',*[f'site:{site} "{name}" parent company subsidiary' for site in sites[:2]]])
                    lead_rows=[row for row in owner_rows if article_key(row["url"]) and ownership_lead(row,name,sites)]
                    if lead_rows and available(1):
                        lead=max(lead_rows,key=lambda row:row.get("date") or "")
                        try:
                            out["searches"]+=1
                            raw=client.fetch_articles([lead["url"]],"Read the official dated source and verify the named legal parent explicitly owns the exact listed publisher as a subsidiary.")
                            for row in source_rows(raw,article=True):
                                if article_key(row["url"])!=article_key(lead["url"]):continue
                                proof=ownership_candidate(row,name,sites)
                                if proof and proof["verified"]:
                                    out["parent_company"]=proof;parent=proof["name"];break
                        except (RuntimeError,ValueError,TypeError):out["errors"].append("Additional ownership verification unavailable.")
                lanes=[("Official developer / product and advertising pages",
                        ([f'site:{site} "{brand}" "ads" "free"' for site in sites[:2]] + [f'site:{site} "{brand}" advertising monetization video ad revenue news' for site in sites[:3]]) or
                        [f'"{name}" "{brand}" official website advertising ad revenue product announcement']),
                       ("Independent partner libraries and industry articles",
                        [f'"{brand}" "{name}" monetization case study ad revenue',f'"{brand}" rewarded video mediation eCPM publisher case study',
                         f'"{name}" advertising monetization interview partnership news',f'"{brand}" ad monetization case study (site:unity.com OR site:admob.google.com OR site:appodeal.com OR site:mintegral.com OR site:digitalturbine.com OR site:liftoff.ai OR site:advertising.inmobi.com)',f'"{brand}" 広告 収益化',f'"{brand}" 광고 수익화']),
                       ("Investor / financial and launch updates",
                        report_queries(parent,brand)+[f'"{parent}" "{brand}" advertising monetization business update'])]
                detected=((out.get("appgoblin") or {}).get("summaries",{}).get("sdk_scan",{}).get("detections",{}))
                sdk_hosts=[]
                mappings={"admob":"admob.google.com","google admob":"admob.google.com","max":"applovin.com","applovin":"applovin.com","levelplay":"unity.com","ironsource":"unity.com","vungle":"liftoff.ai","liftoff":"liftoff.ai","liftoff monetize":"liftoff.ai","inmobi":"advertising.inmobi.com","fyber":"digitalturbine.com","digital turbine":"digitalturbine.com","dt exchange":"digitalturbine.com"}
                for names in detected.values():
                    for vendor in names:
                        v=str(vendor).casefold().strip().removeprefix("www.")
                        host=mappings.get(v,v)
                        if host_matches(host,PARTNER_HOSTS) and re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,}",host):sdk_hosts.append(host)
                if sdk_hosts:
                    lanes[1][1].insert(1,f'"{brand}" monetization case study site:{sdk_hosts[0]}')
                new=[]
                for lane,queries in lanes:
                    if out["searches"]>=EXTENDED_RESEARCH_CALLS-2 or not available(1):break
                    rows=discover("Find exact publisher/app sources for "+lane+". Return original source URLs and concrete dated advertising, monetization, product or financial evidence, including regional-language sources. Do not infer current mediation.",queries[:6])
                    out["research_lanes"].append(lane)
                    out["evidence"]=[]
                    collect(rows)
                    new.extend(out["evidence"])
                # Reviewed user links are additional leads, scoped to the publisher;
                # only fetched text matching the app/company may influence a draft.
                reviewed=[]
                if reviewed_sources:
                    reviewed=[r.get("url") for r in reviewed_sources(name)[:3] if article_key(r.get("url"))]
                out["evidence"]=existing
                # Deduplicate and visit sources from several lanes, not only the top
                # three hits. Keep a hard budget and preserve previously read evidence.
                pool=[];seen=set(tried)
                titles={r["source"]:r.get("title","") for r in new+candidates}
                for url in [*reviewed,*select_article_urls(new,[]),*[r["source"] for r in new+candidates]]:
                    key=article_key(url)
                    if key and key not in seen and not u_is_index(url,titles.get(url,"")):
                        pool.append(url);seen.add(key)
                remaining=max(0,EXTENDED_ARTICLE_LIMIT-len(tried))
                pool=pool[:remaining]
                for start_idx in range(0,len(pool),ARTICLE_URLS):
                    if out["searches"]>=EXTENDED_RESEARCH_CALLS or not available():break
                    batch=pool[start_idx:start_idx+ARTICLE_URLS]
                    out["searches"]+=1
                    allowed={article_key(u) for u in batch}
                    read=[]
                    try:
                        response=client.fetch_articles(batch,f"Read original sources for {name}, exact app {app}, and verified parent {parent}. Retrieve exact advertising revenue and its comparison period, demand, fill, specific ad format, named bidder or mediation strategy, user experience/retention, ad-free or monetization product changes, and dated financial/partner results. For first-party ad design preserve the actual decision about rewarded versus other formats, explicit opt-in choices and player feedback even without numeric results. For official dated shutdown notices preserve the exact app headline and explicit end-of-service date label or full sentence. Preserve exact dated publisher statements about current app-level monetization priorities, including constraints and objectives even without a case-study outcome. Separate app-level from group-level and historical evidence.")
                        read=[r for r in source_rows(response,article=True) if article_key(r["url"]) in allowed and len(r["_text"].strip())>=100]
                    except (RuntimeError,ValueError,TypeError):
                        out["errors"].append("Additional source read unavailable; keeping earlier evidence.")
                    prior=out["evidence"][:];out["evidence"]=[]
                    collect(read,verified=True)
                    verified=out["evidence"]
                    promoted={article_key(r["source"]) for r in verified if not r.get("context_only")}
                    out["evidence"]=verified+[r for r in prior if article_key(r["source"]) not in promoted]
                    fetched={article_key(r["url"]) for r in read}
                    out["article_check"]["attempted"]+=len(batch)
                    out["article_check"]["read"]+=len(fetched)
                    out["article_results"].extend({"url":u,"status":"Matched article evidence" if article_key(u) in promoted else "Read; no supported claim for this app or publisher" if article_key(u) in fetched else "Article text unavailable"} for u in batch)
                unique={}
                for row in out["evidence"]:
                    key=article_key(row["source"]) or row["source"]
                    if key not in unique or (unique[key].get("context_only") and not row.get("context_only")):unique[key]=row
                out["evidence"]=list(unique.values())
                out["article_check"]["matched"]=sum(not r.get("context_only") and r.get("read_mode") in ("page text","article extract") for r in out["evidence"])
            if website_rows:
                prior=out['evidence'][:];out['evidence']=[]
                collect(website_rows,verified=True)
                site_results=out['evidence'][:];out['evidence']=prior
                known={article_key(r['source']) for r in prior if not r.get('context_only')}
                out['evidence']=[r for r in site_results+website_context if article_key(r['source']) not in known]+prior
                unique={}
                for row in out['evidence']:
                    key=article_key(row['source']) or row['source']
                    if key not in unique or unique[key].get('context_only') and not row.get('context_only'):unique[key]=row
                out['evidence']=list(unique.values())
            if hasattr(client,"fetch_articles"):
                for row in out["evidence"]:
                    if row.get("read_mode") not in ("page text","article extract"):
                        row["context_only"]=True
            out["status"]="company_evidence" if out["identity"] else "company_name_not_verified"
            out["recommendation"]=ranked_suggest(out["identity"],out["evidence"],out["appgoblin"],recipient_focus)
            out["pitch"]=(out["recommendation"] or {}).get("opener")
        except (RuntimeError, ValueError) as e:
            out["errors"].append(str(e))
            out["status"]="partial_search_failure" if out["identity"] else "search_failure"
        finally:
            # EDGAR is a separate documented regulator data API, not a
            # second route to the web-search provider. It works with an
            # exact operating issuer or previously verified legal parent.
            added_report=False
            if direct_evidence:
                existing={article_key(r["source"]) for r in out["evidence"] if not r.get("context_only")}
                more=[r for r in direct_evidence if article_key(r["source"]) not in existing]
                if more:out["evidence"].extend(more);added_report=True
            if deep and google and not early_google and out.get("identity") and not any(
                    r.get("monetization") and r.get("exact_app") and not r.get("context_only") and r.get("read_mode") in ("page text","article extract") for r in out["evidence"]):
                cases=google.cases(out["identity"])
                out["research_lanes"].append("Public Google advertising resource sitemaps and exact case reads")
                if cases:
                    out["evidence"]=[r for r in out["evidence"] if r.get("source") not in {x["source"] for x in cases}]+cases
                    added_report=True
            if google:
                out["google_public_calls"]=google.calls
                out["google_public_errors"]=google.errors
            if deep and self.sec_factory and out.get("identity") and (not early_sec or owner_cik_hint or out.get("parent_company")) and not any(
                    r.get("business_signal") and not r.get("context_only") for r in out["evidence"]):
                sec=self.sec_factory()
                exact=out["identity"]
                if owner_cik_hint and not out.get("parent_company") and hasattr(sec,"find_parent"):
                    proof=sec.find_parent(exact["publisher"],owner_cik_hint)
                    if proof:out["parent_company"]=proof
                reports=sec.find(exact["publisher"],exact["app"],out.get("parent_company"))
                out["sec_calls"]=sec.calls
                out["sec_errors"]=sec.errors
                out["research_lanes"].append("Official SEC exact-issuer reports")
                if reports:
                    out["evidence"]=[r for r in out["evidence"] if r.get("source") not in {x["source"] for x in reports}]+reports
                    added_report=True
            if not out.get("pitch") or added_report:
                identity=out.get("identity")
                report=out.get("appgoblin") or {}
                summary=report.get("summaries",{}).get("summary",{})
                if not identity and is_id and summary:
                    name=summary.get("app_name") or "this app"
                    identity={"app":name,"publisher":"Unverified","source":report.get("source"),
                              "category":summary.get("category"),"ads_disclosed":False,"iap_disclosed":False,"availability_unverified":True}
                    out["appgoblin_only"]=True
                if identity:
                    # Keep already retrieved and verified articles even if a
                    # later optional research lane fails. Never promote previews.
                    verified_evidence=[r for r in out["evidence"] if not r.get("context_only") and r.get("read_mode") in ("page text","article extract")]
                    out["recommendation"]=ranked_suggest(identity,verified_evidence,report,recipient_focus)
                    out["pitch"]=(out["recommendation"] or {}).get("opener")
            for item in out["evidence"]:
                item.pop("_text",None)
                item.pop("precomputed_specifics",None)
            out["coverage"]={
                "Store identity":"Verified" if out.get("identity") else "Not verified",
                "Store-linked website":"Read" if any(x["status"]=="Read" for x in out["website_checks"]) else "Unavailable" if out["website_checks"] else "No developer website found / not read",
                "Search scope": "Independent public sources only; broader news not checked" if source_only or out.get("efficient_early_exit") else "Efficient research (max 10 search-service RPCs)" if economical else "Thorough bounded search (up to 15 calls / 12 article reads)" if deep else "Standard bounded search",
                "AppGoblin":"Available (modeled)" if (out.get("appgoblin") or {}).get("summaries") else "Not available",
                "Parent ownership":"Verified" if out.get("parent_company") else "Not established / not needed for confirmed issuer",
                "Financial/business report":"Verified source read" if any(x.get("business_signal") and not x.get("context_only") for x in out["evidence"]) else "No usable report verified",
                "Partner monetization case":"Verified source read" if any(x.get("monetization") and not x.get("context_only") and not x.get("cached_historical_case") for x in out["evidence"]) else "Previously verified; current source read unavailable" if any(x.get("cached_historical_case") for x in out["evidence"]) else "No usable case verified",
                "Recent ad-monetization news":"Verified source read" if any(x.get("news_signal") and not x.get("context_only") for x in out["evidence"]) else "No usable news verified",
            }
            out["search_rpc_calls"]=getattr(client,"index",None)
            if getattr(client,"budget_exhausted",False):out["coverage"]["Search availability"]="Local efficient-research budget reached; results may be partial"
            blocked=getattr(client,"blocked_status",None)
            if getattr(client,"rate_limited",False):
                blocked=429
                out["coverage"]["Search availability"]="Rate limited; results may be partial"
                if getattr(client,"retry_after",None):out["retry_after"]=str(client.retry_after)[:100]
            if blocked:
                out["search_blocked_status"]=blocked
                out["coverage"].setdefault("Search availability",f"HTTP {blocked}; results may be partial")
                if not any(f"HTTP {blocked}" in err for err in out["errors"]):
                    out["errors"].append(f"Search provider returned HTTP {blocked}; results may be partial.")
            out["elapsed_sec"]=round(time.monotonic()-started,2)
        return out

if __name__ == "__main__":
    import sys
    print(json.dumps(Desk().research(sys.argv[1],deep=True),ensure_ascii=False,indent=2))

