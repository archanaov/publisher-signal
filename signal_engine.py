"""Standalone Publisher Signal. Anonymous company-level evidence only."""
import json
import re
import time
from datetime import date
from pitch import ranked_suggest, clean
from appgoblin import signals
from apple_lookup import lookup as apple_lookup, identity as apple_identity
from website_research import store_links, merge_links, navigation, product_facts, match_seed
from source_catalog import catalog_matches
from business_reports import report_queries, report_row
from publisher_context import ownership_candidate,news_row,host_matches,PARTNER_HOSTS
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

def descriptive_case_aliases(app,publisher):
    """Only derive a research alias from an explicit descriptive by-label."""
    m=re.fullmatch(r"(.{6,90})\s+by\s+(.{5,65})",publisher,re.I)
    if not m or len(m[2].split())>5:return None
    brand=re.split(r"\s+[-–—|]\s+|[:™®]",app,1)[0].strip()
    descriptor=re.split(r"\s+[-–—|]\s+|[:™®]",app,1)
    if len(clean(brand))<5 or len(clean(m[2]))<5 or len(descriptor)<2:return None
    return brand,m[2].strip(),descriptor[1]

def paired_descriptive_case(alias,title,body):
    if not alias:return False
    brand,owner,descriptor=alias
    def has(word,text):return f" {clean(word)} " in f" {clean(text)} "
    if not all(has(word,text) for word in (brand,owner) for text in (title,body)):return False
    if re.search(r"\b"+re.escape(clean(brand))+r"\s+(?:2|ii|sequel)\b",clean(title)):return False
    descriptors={x for x in clean(descriptor).split() if len(x)>=4 and x not in {"free","with","game","mobile","android","apps"}}
    if len(descriptors)<2:return False
    if len(descriptors.intersection(clean(body).split()))<2:return False
    return bool(re.search(r"\b(?:app|application|mobile game)\b",clean(body)))
    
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
    def __init__(self):
        self.session = None
        self.index = 0
        self.rate_limited = False

    def rpc(self, method, params, notification=False):
        if self.rate_limited: raise RuntimeError("Search rate limit reached; no further requests.")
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
            if e.code == 429: self.rate_limited=True
            raise RuntimeError(f"Search provider returned HTTP {e.code}; no paid fallback used.") from None
        except (URLError, TimeoutError) as e:
            raise RuntimeError(f"Search connection failed: {e}") from None
        if "error" in msg:
            raise RuntimeError(str(msg["error"].get("message", "Search rejected the request."))[:240])
        return msg.get("result", {})

    def search(self, objective, queries):
        return self.call("web_search",{"objective":objective,"search_queries":queries})

    def fetch(self,url,objective):
        return self.call("web_fetch",{"urls":[url],"objective":objective})

    def fetch_articles(self, urls, objective):
        return self.call("web_fetch", {"urls": list(urls)[:ARTICLE_URLS], "objective": objective})

    def call(self,name,arguments):
        if self.index == 0:
            self.rpc("initialize", {"protocolVersion":PROTOCOL,"capabilities":{},"clientInfo":{"name":"Publisher Signal","version":"0.1"}})
            self.rpc("notifications/initialized", {}, notification=True)
        result = self.rpc("tools/call", {"name":name,"arguments":arguments})
        if result.get("isError"):
            raise RuntimeError(str(result.get("content", ""))[:280])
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

def select_article_urls(evidence, catalog):
    """Read at most one reviewed bookmark and then the strongest independent search leads."""
    ordered = sorted(evidence, key=lambda row: (not row.get("context_only"),
                     row.get("exact_app", False), row.get("monetization", False), row.get("product_doc", False), row.get("liveops_hint",False), bool(row.get("date"))), reverse=True)
    # Reserve one of the three reads for the strongest issuer report, when available.
    reports=sorted((r for r in ordered if r.get("business_report")),
                   key=lambda r:(r.get("preview_relevant",False),r.get("date") or "", "sec.gov/Archives/" in r["source"],
                                 bool(re.search(r"reports|results|earnings",r["title"],re.I))),reverse=True)
    all_urls = [r["source"] for r in reports[:1]] + list(catalog[:1]) + [r["source"] for r in ordered if not r.get("business_report")] + [r["source"] for r in reports[1:]] + list(catalog[1:])
    selected, seen = [], set()
    for url in all_urls:
        key = article_key(url)
        if key and key not in seen and not u_is_index(url):
            selected.append(url)
            seen.add(key)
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
    found=[]
    patterns=(
        (r"watch (?:an |a video )?ads?(?: video)? (?:to|for) (?:get |earn |unlock |receive )?(?:a |extra |more )?hints?", "watch an ad for a hint"),
        (r"watch (?:an |a video )?ads?(?: video)? (?:to|for) (?:get |earn |receive )?(?:extra |more )?coins", "watch an ad for coins"),
        (r"watch (?:an |a video )?ads?(?: video)? to (?:revive|continue the run)", "watch an ad to continue a run"),
    )
    for pattern, label in patterns:
        if re.search(pattern,text,re.I):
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
    # Keep explicit product facts separate from inferred monetization opportunities.
    sections=re.split(r"(?:^|\n)\s*#{0,6}\s*(?:What[’']?s new|What is new)\s*(?:\n|$)",text,maxsplit=1,flags=re.I)
    if len(sections)==1:
        sections=re.split(r"\bWhat[’']?s new\b\s*[:–-]\s*",text,maxsplit=1,flags=re.I)
    notes=re.split(r"\n\s*(?:#{1,6}\s+|App support|Data safety|About the developer|More by|Similar games|Flag as inappropriate)",sections[1],maxsplit=1,flags=re.I)[0][:600] if len(sections)==2 else ""
    features={
        "alarm_utility":bool(re.search(r"\balarm(?: clock)?\b",main,re.I) and re.search(r"\bwake[- ]?up\b|\balarm dismissal\b",main,re.I)),
        "battle_progression":bool(re.search(r"\b(?:battle|fight|combat)\w*\b",main,re.I) and re.search(r"\b(?:armor|armour|equipment|potions?|gear|weapon upgrades?)\b",main,re.I)),
        "survival_defence":bool(re.search(r"\b(?:survive|survival|dawn|night)\b",main,re.I) and re.search(r"\b(?:tower.defen[cs]e|defen[cs]e|defend|monster|devil|room|attack)\w*\b",main,re.I)),
        "driving_missions":bool(re.search(r"\b(?:car|truck|bike|vehicle|driving|racing)\b",main,re.I)
                              and re.search(r"\b(?:missions?|stunts?|free.roam|open.world)\b",main,re.I)),
        "merge_puzzles":bool(re.search(r"\b(?:merge|merging)\b",main,re.I) and re.search(r"\b(?:puzzles?|story|levels?|items?)\b",main,re.I)),
        "performance_update":bool(re.search(r"\b(?:improv\w*|optim[izs]\w*|enhanc\w*)\b.{0,40}\b(?:performance|stability|low.end devices)\b|\b(?:performance|stability)\b.{0,40}\b(?:improv\w*|optim[izs]\w*)\b",notes,re.I|re.S)),
        "stunt_update":bool(re.search(r"\b(?:new|added)\b.{0,30}\bstunt(?:s| levels?)?\b|\bstunt(?:s| levels?)?\b.{0,30}\badded\b",notes,re.I|re.S)),
        "content_update":bool(re.search(r"\b(?:new|added)\b.{0,30}\b(?:levels|chapters|missions|modes|events)\b",notes,re.I|re.S)),
        "daily_games":bool(re.search(r"\bdaily\b.{0,50}\b(?:games?|puzzles?|crosswords?)\b|\b(?:games?|puzzles?|crosswords?)\b.{0,50}\bdaily\b",main,re.I)),
        "membership":bool(re.search(r"\b(?:membership|members.only|VIP members|subscription|paid members)\b",main,re.I)),
        "immersive_game":bool(re.search(r"\bMMORPG\b|open[- ]world.{0,30}\b(?:game|RPG)\b|\b(?:multiplayer role.playing|immersive RPG)\b",main,re.I)),
        "editorial_video":bool(re.search(r"\b(?:newsroom|journalism|editorial content|news articles?|news & magazines|celebrity news|breaking(?: [a-z]+){0,3} news)\b",main,re.I) and re.search(r"\b(?:videos?|video content)\b",main,re.I)),
    }
    return {"iap_disclosed":bool(re.search(r"in[- ]app purchases",text,re.I)),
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
    for row in rows:
        u = urlsplit(row["url"])
        if (PACKAGE.fullmatch(ident) and u.netloc == "play.google.com" and u.path == "/store/apps/details"
                and parse_qs(u.query).get("id") == [ident]):
            match = re.search(r"\[([^\]\n]{2,100})\]\(https://play\.google\.com/store/apps/(?:dev\?id=|developer\?id=)", row["_text"])
            if match:
                return {"app":clean_store_title(row["title"]), "publisher":match.group(1), "source":row["url"], "ads_disclosed":bool(re.search(r"contains[\s*_\-]+ads",row["_text"],re.I)), "official_sites":official_sites(row["_text"]), "website_links":store_links(row["_text"],article_key), **store_signals(row["_text"])}
        if u.netloc == "apps.apple.com" and APP_ID.fullmatch(ident) and u.path.rstrip("/").endswith("/id"+ident):
            match = re.search(r"Developer\s*\n+\s*([^\n]{2,100})",row["_text"])
            if match:
                return {"app":clean_store_title(row["title"]),"publisher":match.group(1),"source":row["url"],"ads_disclosed":bool(re.search(r"contains[\s*_\-]+ads",row["_text"],re.I)), "platform":"iOS", "store_id":ident, "official_sites":official_sites(row["_text"]), "website_links":store_links(row["_text"],article_key), **store_signals(row["_text"])}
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

def u_is_index(url):
    path = urlsplit(url).path.rstrip("/").rsplit("/",1)[-1]
    return path in {"case-studies","success-stories","case","casestudies"}

class Desk:
    def __init__(self, client_factory=Search):
        self.client_factory=client_factory
    def research(self, value, recipient_focus=None, deep=False, reviewed_sources=None):
        ident=normalize(value)
        started=time.monotonic()
        out={"input":ident,"identity":None,"evidence":[],"appgoblin":None,"status":"identity_unverified","errors":[],"searches":0,
             "article_check":{"attempted":0,"read":0,"matched":0},"article_results":[],"research_lanes":[],"website_checks":[],"website_calls":0,"store_direct_calls":0}
        client=self.client_factory()
        ios_bundle=ident.startswith("ios:")
        if ios_bundle:ident=ident[4:]
        is_ios=bool(ios_bundle or APP_ID.fullmatch(ident))
        is_id=bool(PACKAGE.fullmatch(ident) or APP_ID.fullmatch(ident))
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
            out["appgoblin"]=signals(ident)
        try:
            direct_rows=[]
            direct_attempt=False
            if is_id and not (ios_bundle and not APP_ID.fullmatch(ident)) and hasattr(client,"fetch") and not getattr(client,"rate_limited",False):
                direct_attempt=True;out["store_direct_calls"]+=1
                exact_url=(out["identity"] or {}).get("source") if is_ios else f"https://play.google.com/store/apps/details?id={ident}&hl=en"
                if not exact_url:exact_url=f"https://apps.apple.com/us/app/id{ident}"
                try:
                    direct_rows=source_rows(client.fetch(exact_url,"Open the exact official store listing. Preserve actual markdown link anchors and URLs for Website, Developer Website, App Support, Privacy Policy and linked developer account. Include exact app name, developer, ad/IAP disclosures and product description, formats and release notes."),article=True)
                    candidate=exact_listing(direct_rows,ident)
                    if candidate and not out["identity"]:out["identity"]=candidate
                    out["research_lanes"].append("Direct store listing")
                except (RuntimeError,ValueError,TypeError) as err:out["errors"].append("Direct store read unavailable; checking public store search.")
            out["searches"]+=1
            try:
                identity=source_rows(client.search("Find the exact official Google Play or Apple App Store publisher listing. Include the exact app listing's ad disclosure, app name, developer, description, daily games/content, membership or subscription, video, specific gameplay mechanics or app features, the current What’s new section (release notes, feature additions, performance improvements), and existing ad placements if explicitly documented. Preserve the actual Website, Developer Website, App Support and Privacy Policy link URLs as markdown anchors. Use only public product and company evidence, not individuals.",[f"{ident} app official store",f"site:{'apps.apple.com' if is_ios else 'play.google.com'} {ident} official listing"]))
            except (RuntimeError,ValueError) as err:
                if not out["identity"]:raise
                out["errors"].append(str(err))
                identity=[]
            found=exact_listing(direct_rows+identity,ident)
            if found and out["identity"]:
                original=out["identity"]
                # Exact store-page signals complement, never replace Apple identity.
                original["iap_disclosed"]=bool(original.get("iap_disclosed") or found.get("iap_disclosed"))
                original["ads_disclosed"]=bool(original.get("ads_disclosed") or found.get("ads_disclosed"))
                original["product_features"]={k:bool(original.get("product_features",{}).get(k) or v) for k,v in found.get("product_features",{}).items()}
                original["official_sites"]=tuple(dict.fromkeys((*original.get("official_sites",()),*found.get("official_sites",()))))
                original["website_links"]=merge_links(original.get("website_links"),found.get("website_links"))
                original["placement_evidence"]=list(dict.fromkeys(original.get("placement_evidence",[])+found.get("placement_evidence",[])))
            elif found:out["identity"]=found
            if out["identity"]:
                for row in direct_rows+identity:
                    u=urlsplit(row["url"])
                    exact=(u.netloc=="play.google.com" and u.path=="/store/apps/details" and parse_qs(u.query).get("id")==[ident]) or (is_ios and u.netloc=="apps.apple.com" and u.path.rstrip("/").endswith("/id"+ident))
                    if exact:
                        out["identity"]["website_links"]=merge_links(out["identity"].get("website_links"),store_links(row["_text"],article_key))
                        flags=store_signals(row["_text"])
                        out["identity"]["iap_disclosed"]=bool(out["identity"].get("iap_disclosed") or flags.get("iap_disclosed"))
                        out["identity"]["ads_disclosed"]=bool(out["identity"].get("ads_disclosed") or re.search(r"contains[\s*_\-]+ads",row["_text"],re.I))
            ag_metrics=((out.get("appgoblin") or {}).get("summaries",{}).get("summary",{}).get("metrics",{}))
            ag_mau=ag_metrics.get("Estimated monthly active users")
            ag_installs=ag_metrics.get("Estimated monthly installs")
            established=type(ag_mau) in (int,float) and type(ag_installs) in (int,float) and ag_mau>=25000 and ag_installs>0 and ag_mau/ag_installs>=10
            initial_features=(out["identity"] or {}).get("product_features",{})
            needs_update=established and not any(initial_features.get(k) for k in ("performance_update","stunt_update","content_update"))
            if (not out["identity"] or not out["identity"]["ads_disclosed"] or not out["identity"].get("iap_disclosed") or not any(initial_features.values()) or needs_update) and ((not is_ios and PACKAGE.fullmatch(ident)) or (is_ios and APP_ID.fullmatch(ident))) and hasattr(client,"fetch") and not direct_attempt:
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
                                verified={**out["identity"],**store_signals(body),
                                          "website_links":merge_links(out["identity"].get("website_links"),store_links(body,article_key)),
                                          "ads_disclosed":bool(re.search(r"contains[\s*_\-]+ads",body,re.I))}
                                break
                    if verified:
                        previous=out["identity"] or {}
                        out["identity"]={**previous,**verified,
                            **({k:previous[k] for k in ("app","publisher","source","platform","store_id","bundle_id","category") if k in previous} if is_ios else {}),
                            "official_sites":tuple(dict.fromkeys((*previous.get("official_sites",()),*verified.get("official_sites",())))),
                            "website_links":merge_links(previous.get("website_links"),verified.get("website_links")),
                            "placement_evidence":list(dict.fromkeys(previous.get("placement_evidence",[])+verified.get("placement_evidence",[]))),
                            "listing_size":verified.get("listing_size") or previous.get("listing_size"),
                            "product_features":{k:bool(previous.get("product_features",{}).get(k) or v) for k,v in verified.get("product_features",{}).items()},
                            "ads_disclosed":bool(previous.get("ads_disclosed") or verified.get("ads_disclosed")),
                            "iap_disclosed":bool(previous.get("iap_disclosed") or verified.get("iap_disclosed"))}
                except (RuntimeError,ValueError) as err:
                    out["errors"].append(str(err))
            if out["identity"]:
                ag_name=((out.get("appgoblin") or {}).get("summaries",{}).get("summary",{}).get("app_name"))
                if ag_name and clean(clean_store_title(ag_name))==clean(out["identity"]["app"]):
                    out["identity"]["app"]=clean_store_title(ag_name)
            if not out["identity"] and is_id:
                return out
            if getattr(client,"rate_limited",False):
                return out
            name=out["identity"]["publisher"] if out["identity"] else ident
            app=(out["identity"] or {}).get("app",name)
            brand=app.split(":")[0].split("™")[0].split("®")[0].strip()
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
                            raw=client.fetch_articles([x['url'] for x in batch],f"Open actual publisher pages linked by the official store for {app} ({name}). Preserve visible markdown navigation links to the exact app, advertising, news, product, investor, FAQ and privacy pages; extract concrete ad-funded product, format, subscription and monetization facts. No personal data or inferred active SDKs.")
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
                            facts=product_facts(row,app,ident,store_signals) if seed['role'] in {"website","support"} else None
                            if facts:
                                apply_facts(facts)
                                website_context.append({'source':row['url'],'title':row['title'],'date':row['date'],'kind':'Store-linked product page (verified scope)','scope':app,'exact_app':True,'monetization':False,'acquisition':False,'context_only':True,'read_mode':row['read_mode']})
                    site_read(chosen,'Store link')
                    tried={article_key(x['url']) for x in chosen}
                    follow=[x for x in merge_links(found_links) if article_key(x['url']) not in tried][:3]
                    if follow and not getattr(client,"rate_limited",False):site_read(follow,'Relevant website link')
                    # Never broaden trusted hosts from a shared privacy or support site.
                    sites=tuple(dict.fromkeys((*sites,*(urlsplit(x['url']).hostname for x in preferred))))
                    i['official_sites']=sites
            bookmarks=catalog_matches(app,name) if out["identity"] else []
            commercial_urls=[url for category,_,url,_,_ in bookmarks if category=="Publisher commercial pages"]
            reviewed_commercial={article_key(url) for url in commercial_urls}
            descriptive_alias=descriptive_case_aliases(app,name)
            if descriptive_alias:brand=descriptive_alias[0]
            long_listing_label=len(name.split())>5
            if long_listing_label and len(brand)>=6 and clean(name).startswith(clean(brand)+" "):
                lookup_name=brand
            else:
                lookup_name=name
            if descriptive_alias:lookup_name=descriptive_alias[1]
            def discover(objective, queries):
                # Record actual search attempts, not guarantees of coverage.
                o=objective.lower()
                lane=("Issuer/interim reports" if "quarterly earnings" in o or "interim results" in o or "legal parent's" in o else
                      "Parent ownership and partner/news" if "parent-company evidence" in o else
                      "Second-pass partner/news/reports" if "different original partner" in o else
                      "Partner cases and recent product news")
                if lane not in out["research_lanes"]:out["research_lanes"].append(lane)
                try:
                    out["searches"]+=1
                    return source_rows(client.search(objective, list(dict.fromkeys(queries))))
                except RuntimeError as err:
                    out["errors"].append(str(err))
                    return []
            hits=discover("Find individual public articles for this exact app or publisher from a publisher, ad-tech partner, or measurement company. Prefer monetization case studies about ad demand, ad revenue, yield, rewarded ads or documented formats. Separate acquisition and payback studies, and look for LiveOps monetization or payer-segment offer case studies (these describe purchase strategy, not ad yield); also look for the publisher’s recent product launches or membership changes involving the exact app.",
                 [f'"{brand}" in app ad monetization',f'"{lookup_name}" ad revenue case study',f'"{brand}" acquisition payback case study',f'"{brand}" LiveOps monetization player segment offers case study'])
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
                    # On a successful read, match against article text as well as the heading.
                    hay=(row["title"]+" "+row["_text"]).lower()
                    norm=lambda s:" ".join(re.findall(r"\w+",s.lower()))
                    alias=norm((out["identity"] or {}).get("app","").split(":")[0].split("™")[0].split("®")[0])
                    exact_name=f" {norm(full_name)} " in f" {norm(hay)} "
                    exact_app=(len(alias)>8 or (len(alias)>=4 and exact_name)) and f" {alias} " in f" {norm(hay)} "
                    exact_brand=long_listing_label and lookup_name!=name and f" {clean(lookup_name)} " in f" {clean(row['title'])} "
                    key=article_key(row["url"])
                    paired_alias=bool(key and host_matches(urlsplit(key).hostname or "",PARTNER_HOSTS) and paired_descriptive_case(descriptive_alias,row["title"],row["_text"]))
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
                    if verified:
                        body_words=norm(row["_text"])
                        exact_label=any(len(label)>=4 and f" {label} " in f" {body_words} "
                                        for label in {norm(full_name), alias, norm(lookup_name)} if label)
                        if not exact_label and not paired_alias:
                            continue
                    host=urlsplit(key).hostname if key else ""
                    first_party=(key in reviewed_commercial and bool(key)
                                 or any(host==site or host.endswith("."+site) for site in sites))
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
                    if not (exact_name or exact_app or exact_brand or paired_alias):
                        continue
                    if key and out["identity"]:
                        update=news_row(row,name,(out["identity"] or {}).get("app",name),sites,verified)
                        if update:
                            out["evidence"].append(update)
                            if len(out["evidence"])>=8:break
                            continue
                    case=bool(re.search(r"case stud(?:y|ies)|success stor(?:y|ies)|\/case[-_]?stud|\/case/",row["title"]+" "+row["url"],re.I))
                    title_entity=f" {clean(lookup_name)} " in f" {clean(row['title'])} " or f" {clean(brand)} " in f" {clean(row['title'])} "
                    title_outcome=bool(re.search(r"fill rates?|CPMs?|ad revenue|ad monetization",row["title"],re.I))
                    rankings=bool(re.search(r"top grossing|top \d+|leaderboard|rankings",row["title"],re.I))
                    liveops_hint=bool(re.search(r"\b(?:liveops|live ops|monetization campaigns|player segments|segmented offers)\b",row["title"]+" "+row["_text"],re.I))
                    if title_entity and (first_party or host_matches(host,PARTNER_HOSTS)) and re.search(r"\b(?:ad revenue|ad monetization|ad yield|eCPM|fill rates?|ad demand)\b",row["_text"],re.I):
                        case=True
                    case=case or (title_entity and liveops_hint and exact_app) or (title_entity and title_outcome and not rankings) or (
                        title_entity and host_matches(host,PARTNER_HOSTS) and bool(re.search(r"ad revenue|fill rates?|monetization|eCPM|ad earnings|advertising revenue",row["_text"],re.I)))
                    if not case or rankings or u_is_index(row["url"]):
                        funding=bool(re.search(r"\b(?:funding round|series [abc] funding|raises .{0,50} funding|raised .{0,50} funding|seed funding)\b",row["title"],re.I))
                        if funding and title_entity and not rankings and len(out["evidence"])<8:
                            out["evidence"].append({"source":row["url"],"title":row["title"],"date":row["date"],"kind":"Funding lead: verify with the company or investor","scope":lookup_name,"exact_app":False,"monetization":False,"acquisition":False,"context_only":True})
                        continue
                    acquisition=bool(re.search(r"user acquisition|\bROAS\b|cost[ -]per[ -]install|on.device installs|app installs|retargeting|install volume|user growth",row["title"]+" "+row["_text"],re.I))
                    yield_signal=bool(re.search(r"ad revenue|\barpdau\b|ad fill|\becpm\b|in.app ad monetization|\bCPMs?\b|fill rates?",row["title"]+" "+row["_text"],re.I))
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
                            r"\b(?:ad (?:revenue|fill)|eCPM|ad ARPDAU|CPMs?|fill rates?)\b",article_body,re.I)
                            and re.search(r"\b(?:grew|increas\w+|improv\w+|higher|lift\w*|boost\w*|"
                                          r"reported|earn\w*|test\w*|generat\w+)\b",article_body,re.I)
                            and re.search(r"\b(?:bidding|mediat\w+|auction\w*|rewarded|interstitials?|"
                                          r"banners?|in.app ads?|ad placements?|ad demand|fill rates?)\b",article_body,re.I))
                    liveops_signal=bool(exact_app and liveops_hint and re.search(r"\b(?:paying|payers?)\b",row["_text"],re.I)
                        and re.search(r"\b(?:non[- ]paying|non[- ]payers?|free players)\b",row["_text"],re.I)
                        and re.search(r"\b(?:segments?|segmented|segmentation|targeted offers|tailored offers)\b",row["_text"],re.I)
                        and re.search(r"\b(?:offers?|campaigns?|events?|bundles?)\b",row["_text"],re.I))
                    kind="Historical LiveOps case: payer segments" if liveops_signal else "Mixed: acquisition and monetization signals" if acquisition and yield_signal else "Potential monetization case" if yield_signal else "Acquisition case" if acquisition else "Case study: scope unverified"
                    app=(out["identity"] or {}).get("app", name)
                    full_app=clean(app)
                    app_exact=len(full_app)>=5 and f" {full_app} " in f" {clean(hay)} "
                    short_app=app.split(":")[0].split("™")[0].split("®")[0].strip()
                    in_title=len(clean(short_app))>=8 and f" {clean(short_app)} " in f" {clean(row['title'])} "
                    if paired_alias:short_app=brand
                    scope=short_app if paired_alias or app_exact or liveops_signal or (in_title and acquisition and not yield_signal) else lookup_name
                    if verified:
                        kind=kind.replace("Potential monetization case","Historical monetization case").replace("Mixed: acquisition and monetization signals","Historical case: acquisition and monetization")
                    out["evidence"].append({"source":row["url"],"title":row["title"],"date":row["date"],"kind":kind,
                        "scope":scope,"exact_app":app_exact or paired_alias or (exact_app and liveops_signal),"monetization":yield_signal,"acquisition":acquisition,"liveops_signal":liveops_signal,"liveops_hint":liveops_hint,
                        "read_mode":row.get("read_mode","search preview"),"context_only":verified and not (yield_signal or acquisition or liveops_signal),"_text":row["_text"]})
                    if len(out["evidence"])>=8:
                        break
            collect(hits)
            if out["identity"] and out["searches"] < RESEARCH_CALLS-1:
                report_hits=discover("Find official quarterly earnings results, shareholder updates, investor-relations reports or SEC 10-Q filings of this exact publisher. Prefer recent documents describing advertising revenue, demand, programmatic volume, new ad-supported products, or the exact game's sustained operating performance and lifecycle. Include international stock exchange interim reports (HKEX, SGX, ASX). Keep results specifically tied to the legal issuer; also seek ad monetization case studies if no report exists.",
                    report_queries(name,brand))
                # Put matched report leads first; retain case study leads within budget.
                old_evidence=out["evidence"]
                out["evidence"]=[]
                collect(report_hits)
                fresh=out["evidence"]
                combined=fresh+old_evidence
                seen=set();out["evidence"]=[]
                for row in sorted(combined,key=lambda x:bool(x.get("business_report")),reverse=True):
                    if row["source"] not in seen:
                        out["evidence"].append(row);seen.add(row["source"])
                reports=[x for x in out["evidence"] if x.get("business_report")]
                ordinary=[x for x in out["evidence"] if not x.get("business_report")]
                out["evidence"]=(sorted(reports,key=lambda r:(r.get("preview_relevant",False),r.get("date") or ""),reverse=True)[:3]+ordinary)[:8]
            # Keep report formats separate from generic ad-tech searching. A
            # broad mixed query can rank articles above non-US exchange reports.
            # Prefer a parent lookup first when the store lists an explicit
            # operating-company legal suffix; otherwise run the interim lane.
            legal_suffix=bool(re.search(r"\b(?:AB|SA|S\.A\.|GmbH|Ltd\.?|Limited|LLC|B\.V\.|AG|Pte\.? Ltd\.?)$",name,re.I))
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
            if (out["identity"] and hasattr(client,"fetch_articles") and not getattr(client,"rate_limited",False)
                  and not any(x.get("business_report") or x.get("monetization") or x.get("news_lead") for x in out["evidence"])
                  and out["searches"]<DEEP_RESEARCH_CALLS-2):
                deeper=discover("Find authoritative parent-company evidence for the listed legal publisher, and original ad-tech partner monetization case studies or recent publisher news about ad revenue, demand, rewarded ads, ad-supported tiers. Prefer an SEC exhibit listing the exact subsidiary when available; never infer ownership from brand similarity.",
                    [f'"{name}" "list of subsidiaries" site:sec.gov',f'"{name}" parent company subsidiary',
                     f'"{brand}" "{name}" case study ad fill site:admob.google.com',
                     f'"{brand}" ad monetization rewarded bidding demand case study',
                     f'"{brand}" ad-supported programmatic advertising launch news'])
                collect(deeper)
                leads=[r for r in deeper if article_key(r["url"]) and ownership_candidate(r,name,sites)]
                if leads and out["searches"]<DEEP_RESEARCH_CALLS-2 and not getattr(client,"rate_limited",False):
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
            if hasattr(client,"fetch_articles") and out["searches"] < DEEP_RESEARCH_CALLS and not getattr(client,"rate_limited",False):
                preview=out["evidence"][:]
                out["evidence"]=[]
                from_catalog=[url for category,_,url,_,_ in catalog_matches(app,name)
                              if category=="Publisher case studies"] if out["identity"] else []
                article_urls=select_article_urls(preview,from_catalog)
                article_stats=out["article_check"]
                article_stats["attempted"]=len(article_urls)
                if article_urls:
                    read=[]
                    try:
                        out["searches"]+=1
                        response=client.fetch_articles(article_urls,
                          f"Read the actual source for listed publisher {name} and exact target app {app} (base title {brand}); distinguish similarly named sequels and other portfolio titles. Extract the specific sentence naming the target app and its operating performance in a business review, or ad monetization evidence. Preserve the actual publisher brand and exact app name in the article, plus executed format or floor-price tests (including banners), historical outcome and product guardrails if described. For a LiveOps case, preserve exact player-paying-status segmentation, offer strategy, events, and the app name; do not treat IAP results as ad yield. Include the issuer's heading and period. Read recent verified product or ad-format announcements, or the relevant section of an earnings release or PDF. Extract title, reporting period/date, correct issuer, named publisher/app, and the exact commercial evidence (advertising revenue direction, premium or open programmatic volume, demand, ad formats, or historical case-study outcome). Preserve the relevant main-text sentences, not navigation or search snippets. Distinguish issuer-wide results from app-level results. If an interim report explicitly describes the exact game’s sustained long-term operations, preserve that sentence and reporting period; never confuse a sequel with the original. Do not infer current app performance.")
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
                     and not any(not x.get("context_only") and (x.get("monetization") or x.get("business_signal") or x.get("news_signal") or x.get("liveops_signal")) for x in out["evidence"])):
                    existing=out["evidence"];out["evidence"]=[]
                    collect(discover("Find a different original partner case study, official publisher ad monetization announcement, or recent shareholder letter with explicit advertising results. Exclude generic acquisition and previously read sources.",
                         [f'"{brand}" advertising revenue fill rate case study',f'"{name}" ad monetization site:admob.google.com',
                          f'"{brand}" LiveOps payer segmentation monetization case study',f'"{brand}" publisher ad-supported programmatic recent news',
                          f'"{name}" "{brand}" interim report long term game operations site:hkexnews.hk']))
                    new_preview=out["evidence"];out["evidence"]=existing
                    tried={article_key(x) for x in article_urls}
                    retry=[u for u in select_article_urls(new_preview,[]) if article_key(u) not in tried][:2]
                    if retry and not getattr(client,"rate_limited",False):
                        try:
                            out["searches"]+=1
                            response=client.fetch_articles(retry,f"Read the precise source for {name} and exact app {app} ({brand}), not a sequel. Retrieve the issuer's title, date, period and exact relevant section on ad outcomes, recent ad monetization launch, exact LiveOps offer segmentation by paying status, or the original app's long-term lifecycle and performance.")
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
                if not out.get("parent_company") and out["searches"]<EXTENDED_RESEARCH_CALLS-5:
                    owner_rows=discover("Find explicit official publisher parent-company evidence or acquisition ownership, not partnerships. Use exact registered company and official source.",
                        [f'"{name}" parent company subsidiary "{brand}"',f'"{name}" "list of subsidiaries" site:sec.gov',*[f'site:{site} "{name}" parent company subsidiary' for site in sites[:2]]])
                    lead_rows=[row for row in owner_rows if article_key(row["url"]) and ownership_candidate(row,name,sites)]
                    if lead_rows and not getattr(client,"rate_limited",False):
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
                         f'"{name}" advertising monetization interview partnership news',f'"{brand}" ad monetization case study (site:unity.com OR site:admob.google.com OR site:appodeal.com OR site:mintegral.com)',f'"{brand}" 広告 収益化',f'"{brand}" 광고 수익화']),
                       ("Investor / financial and launch updates",
                        report_queries(parent,brand)+[f'"{parent}" "{brand}" advertising monetization business update'])]
                detected=((out.get("appgoblin") or {}).get("summaries",{}).get("sdk_scan",{}).get("detections",{}))
                sdk_hosts=[]
                mappings={"admob":"admob.google.com","google admob":"admob.google.com","max":"applovin.com","applovin":"applovin.com","levelplay":"unity.com","ironsource":"unity.com"}
                for names in detected.values():
                    for vendor in names:
                        v=str(vendor).casefold().strip().removeprefix("www.")
                        host=mappings.get(v,v)
                        if host_matches(host,PARTNER_HOSTS) and re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,}",host):sdk_hosts.append(host)
                if sdk_hosts:
                    lanes[1][1].insert(1,f'"{brand}" monetization case study site:{sdk_hosts[0]}')
                new=[]
                for lane,queries in lanes:
                    if out["searches"]>=EXTENDED_RESEARCH_CALLS-2 or getattr(client,"rate_limited",False):break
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
                for url in [*reviewed,*select_article_urls(new,[]),*[r["source"] for r in new+candidates]]:
                    key=article_key(url)
                    if key and key not in seen and not u_is_index(url):
                        pool.append(url);seen.add(key)
                remaining=max(0,EXTENDED_ARTICLE_LIMIT-len(tried))
                pool=pool[:remaining]
                for start_idx in range(0,len(pool),ARTICLE_URLS):
                    if out["searches"]>=EXTENDED_RESEARCH_CALLS or getattr(client,"rate_limited",False):break
                    batch=pool[start_idx:start_idx+ARTICLE_URLS]
                    out["searches"]+=1
                    allowed={article_key(u) for u in batch}
                    read=[]
                    try:
                        response=client.fetch_articles(batch,f"Read original sources for {name}, exact app {app}, and verified parent {parent}. Retrieve specific advertising revenue, demand, fill, monetization, format, product changes, and dated financial/partner results. Separate app-level from group-level and historical evidence.")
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
            for item in out["evidence"]:
                item.pop("_text", None)
        except (RuntimeError, ValueError) as e:
            out["errors"].append(str(e))
            out["status"]="partial_search_failure" if out["identity"] else "search_failure"
        finally:
            if not out.get("pitch"):
                identity=out.get("identity")
                report=out.get("appgoblin") or {}
                summary=report.get("summaries",{}).get("summary",{})
                if not identity and is_id and summary:
                    name=summary.get("app_name") or "this app"
                    identity={"app":name,"publisher":"Unverified","source":report.get("source"),
                              "category":summary.get("category"),"ads_disclosed":False,"iap_disclosed":False,"availability_unverified":True}
                    out["appgoblin_only"]=True
                if identity:
                    out["recommendation"]=ranked_suggest(identity,[],report,recipient_focus)
                    out["pitch"]=(out["recommendation"] or {}).get("opener")
            for item in out["evidence"]:
                item.pop("_text",None)
            out["coverage"]={
                "Store identity":"Verified" if out.get("identity") else "Not verified",
                "Store-linked website":"Read" if any(x["status"]=="Read" for x in out["website_checks"]) else "Unavailable" if out["website_checks"] else "No developer website found / not read",
                "Search scope": "Thorough bounded search (up to 15 calls / 12 article reads)" if deep else "Standard bounded search",
                "AppGoblin":"Available (modeled)" if (out.get("appgoblin") or {}).get("summaries") else "Not available",
                "Parent ownership":"Verified" if out.get("parent_company") else "Not established / not needed for confirmed issuer",
                "Financial/business report":"Verified source read" if any(x.get("business_signal") and not x.get("context_only") for x in out["evidence"]) else "No usable report verified",
                "Partner monetization case":"Verified source read" if any(x.get("monetization") and not x.get("context_only") for x in out["evidence"]) else "No usable case verified",
                "Recent ad-monetization news":"Verified source read" if any(x.get("news_signal") and not x.get("context_only") for x in out["evidence"]) else "No usable news verified",
            }
            if getattr(client,"rate_limited",False):out["coverage"]["Search availability"]="Rate limited; results may be partial"
            out["elapsed_sec"]=round(time.monotonic()-started,2)
        return out

if __name__ == "__main__":
    import sys
    print(json.dumps(Desk().research(sys.argv[1],deep=True),ensure_ascii=False,indent=2))

