"""Standalone Publisher Signal. Anonymous company-level evidence only."""
import json
import re
import time
from pitch import ranked_suggest, clean
from appgoblin import signals
from source_catalog import catalog_matches
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

ENDPOINT = "https://mcp.parallel.ai/mcp?tools=web_search,web_fetch"
PROTOCOL = "2025-03-26"
PACKAGE = re.compile(r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+")
APP_ID = re.compile(r"[0-9]{5,15}")

def normalize(value):
    value = value.strip()
    if not value or len(value) > 250 or any(ord(c) < 32 for c in value):
        raise ValueError("Enter a store link, bundle ID, or public company name.")
    if value.startswith(("http:", "https:")):
        url = urlsplit(value)
        if url.scheme != "https" or url.netloc not in {"play.google.com", "apps.apple.com"}:
            raise ValueError("Use an official HTTPS Google Play or App Store listing.")
        if url.netloc == "play.google.com" and url.path == "/store/apps/details":
            ids = parse_qs(url.query).get("id", [])
            if len(ids) == 1 and PACKAGE.fullmatch(ids[0]):
                return ids[0]
        if url.netloc == "apps.apple.com" and "/app/" in url.path:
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

    def rpc(self, method, params, notification=False):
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
                    for raw in response:
                        if raw.startswith(b"data:"):
                            msg = json.loads(raw[5:])
                            if msg.get("id") == self.index:
                                break
                    else:
                        raise RuntimeError("Search returned no matching response.")
                else:
                    msg = json.loads(response.read(1024*1024))
        except HTTPError as e:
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

def source_rows(result):
    output = []
    for row in result.get("results", []):
        url = row.get("url","")
        parsed = urlsplit(url)
        if parsed.scheme != "https" or not parsed.hostname or parsed.username:
            continue
        excerpts = row.get("excerpts") or ([row["full_content"]] if row.get("full_content") else [])
        output.append({"url":url, "title":row.get("title") or parsed.hostname,
                       "date":row.get("publish_date"), "_text":"\n".join(excerpts)[:8500]})
    return output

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
    return {"iap_disclosed":bool(re.search(r"in[- ]app purchases",text,re.I)),
            "placement_evidence":found,"listing_size":size.group(1) if size else None,
            "review_keywords":keywords}

def exact_listing(rows, ident):
    for row in rows:
        u = urlsplit(row["url"])
        if (u.netloc == "play.google.com" and u.path == "/store/apps/details"
                and parse_qs(u.query).get("id") == [ident]):
            match = re.search(r"\[([^\]\n]{2,100})\]\(https://play\.google\.com/store/apps/(?:dev\?id=|developer\?id=)", row["_text"])
            if match:
                return {"app":row["title"].split(" - Apps on Google Play")[0], "publisher":match.group(1), "source":row["url"], "ads_disclosed":"contains ads" in row["_text"].lower(), **store_signals(row["_text"])}
        if u.netloc == "apps.apple.com" and u.path.endswith("/id"+ident):
            match = re.search(r"Developer\s*\n+\s*([^\n]{2,100})",row["_text"])
            if match:
                return {"app":row["title"].split(" - App Store")[0],"publisher":match.group(1),"source":row["url"],"ads_disclosed":False, **store_signals(row["_text"])}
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
    def research(self, value, recipient_focus=None):
        ident=normalize(value)
        started=time.monotonic()
        out={"input":ident,"identity":None,"evidence":[],"appgoblin":None,"status":"identity_unverified","errors":[],"searches":0}
        client=self.client_factory()
        try:
            out["searches"]+=1
            identity=source_rows(client.search("Find the exact official Google Play or Apple App Store publisher listing. Use only public product and company evidence, not individuals.",[f"{ident} app official store",f"site:play.google.com {ident} official listing"]))
            out["identity"]=exact_listing(identity,ident)
            is_id=bool(PACKAGE.fullmatch(ident) or APP_ID.fullmatch(ident))
            if not out["identity"] and PACKAGE.fullmatch(ident) and hasattr(client,"fetch"):
                out["searches"]+=1
                exact=f"https://play.google.com/store/apps/details?id={ident}"
                fetched=client.fetch(exact,"Official product name, developer account link and ads disclosure only.")
                out["identity"]=exact_listing(source_rows(fetched),ident)
            if not out["identity"] and is_id:
                return out
            name=out["identity"]["publisher"] if out["identity"] else ident
            app=(out["identity"] or {}).get("app",name)
            brand=app.split(":")[0].strip()
            long_listing_label=len(name.split())>5
            if long_listing_label and len(brand)>=6 and clean(name).startswith(clean(brand)+" "):
                lookup_name=brand
            else:
                lookup_name=name
            out["searches"]+=1
            hits=source_rows(client.search("Find public ad-tech partner case studies about this exact publisher or app. Prefer monetization experiments and disclosed formats; clearly separate acquisition studies. Company and product evidence only, not individuals.",[f"{lookup_name} ad monetization case study",f"{lookup_name} user acquisition case study",f"{brand} ad revenue case study",f"{lookup_name} app studio funding announcement publisher newsroom"]))
            if not hits and out["identity"]:
                out["errors"].append("No case-study search results returned.")
            def collect(rows):
                full_name=name.lower()
                known={x["source"] for x in out["evidence"]}
                for row in rows:
                    if row["url"] in known:
                        continue
                    hay=(row["title"]+" "+row["_text"]).lower()
                    norm=lambda s:" ".join(re.findall(r"\w+",s.lower()))
                    alias=norm((out["identity"] or {}).get("app","").split(":")[0])
                    exact_name=f" {norm(full_name)} " in f" {norm(hay)} "
                    exact_app=len(alias)>8 and f" {alias} " in f" {norm(hay)} "
                    exact_brand=long_listing_label and lookup_name!=name and f" {clean(lookup_name)} " in f" {clean(row['title'])} "
                    if not (exact_name or exact_app or exact_brand):
                        continue
                    case=bool(re.search(r"case stud(?:y|ies)|success stor(?:y|ies)|\/case[-_]?stud|\/case/",row["title"]+" "+row["url"],re.I))
                    title_entity=f" {clean(lookup_name)} " in f" {clean(row['title'])} " or f" {clean(brand)} " in f" {clean(row['title'])} "
                    title_outcome=bool(re.search(r"fill rates?|CPMs?|ad revenue|ad monetization",row["title"],re.I))
                    rankings=bool(re.search(r"top grossing|top \d+|leaderboard|rankings",row["title"],re.I))
                    case=case or (title_entity and title_outcome and not rankings)
                    if not case or rankings or u_is_index(row["url"]):
                        funding=bool(re.search(r"\b(?:funding round|series [abc]|raises|raised|investment)\b",row["title"],re.I))
                        if funding and title_entity and not rankings and len(out["evidence"])<8:
                            out["evidence"].append({"source":row["url"],"title":row["title"],"date":row["date"],"kind":"Funding lead: verify with the company or investor","scope":lookup_name,"exact_app":False,"monetization":False,"acquisition":False,"context_only":True})
                        continue
                    acquisition=bool(re.search(r"user acquisition|\bROAS\b|cost[ -]per[ -]install|on.device installs|app installs|retargeting|install volume|user growth",row["title"]+" "+row["_text"],re.I))
                    yield_signal=bool(re.search(r"ad revenue|\barpdau\b|ad fill|\becpm\b|in.app ad monetization|\bCPMs?\b|fill rates?",row["title"]+" "+row["_text"],re.I))
                    kind="Mixed: acquisition and monetization signals" if acquisition and yield_signal else "Potential monetization case" if yield_signal else "Acquisition case" if acquisition else "Case study: scope unverified"
                    app=(out["identity"] or {}).get("app", name)
                    full_app=clean(app)
                    app_exact=len(full_app)>=5 and f" {full_app} " in f" {clean(hay)} "
                    short_app=app.split(":")[0].strip().rstrip("®™").strip()
                    in_title=len(clean(short_app))>=8 and f" {clean(short_app)} " in f" {clean(row['title'])} "
                    scope=short_app if app_exact or (in_title and acquisition and not yield_signal) else lookup_name
                    out["evidence"].append({"source":row["url"],"title":row["title"],"date":row["date"],"kind":kind,
                        "scope":scope,"exact_app":app_exact,"monetization":yield_signal,"acquisition":acquisition,"_text":row["_text"]})
                    if len(out["evidence"])>=8:
                        break
            collect(hits)
            if out["identity"] and not any(r["monetization"] for r in out["evidence"]):
                # At most one verified, target-matched case bookmark is tried, within the existing budget.
                known={r["source"].rstrip("/") for r in out["evidence"]}
                matches=catalog_matches(out["identity"]["app"],out["identity"]["publisher"])
                first=next((url for category,_,url,_,_ in matches if category=="Publisher case studies"
                            and url.rstrip("/") not in known),None)
                if first and hasattr(client,"fetch") and out["searches"]<4:
                    try:
                        out["searches"]+=1
                        collected=client.fetch(first,"Only the publisher, title, date, documented ad formats and distinction between acquisition or monetization.")
                        collect(source_rows(collected))
                    except RuntimeError as err:
                        out["errors"].append(str(err))
            if out["identity"] and out["searches"]<4 and not any(r["monetization"] for r in out["evidence"]):
                try:
                    out["searches"]+=1
                    alternate=client.search("Find publisher-side monetization case studies reporting ad revenue, CPM or fill for this app. Prefer the supply partner’s own article. Exclude acquisition campaigns and individual profiles.",[f"{lookup_name} ad fill case study",f"{brand} bidding monetization",f"{lookup_name} publisher ad CPM"])
                    collect(source_rows(alternate))
                except RuntimeError as err:
                    out["errors"].append(str(err))
            out["status"]="company_evidence" if out["identity"] else "company_name_not_verified"
            if out["identity"] and is_id:
                out["appgoblin"]=signals(ident)
            out["recommendation"]=ranked_suggest(out["identity"],out["evidence"],out["appgoblin"],recipient_focus)
            out["pitch"]=(out["recommendation"] or {}).get("opener")
            for item in out["evidence"]:
                item.pop("_text", None)
        except (RuntimeError, ValueError) as e:
            out["errors"].append(str(e))
            out["status"]="partial_search_failure" if out["identity"] else "search_failure"
        finally:
            for item in out["evidence"]:
                item.pop("_text",None)
            out["elapsed_sec"]=round(time.monotonic()-started,2)
        return out

if __name__ == "__main__":
    import sys
    print(json.dumps(Desk().research(sys.argv[1]),ensure_ascii=False,indent=2))
