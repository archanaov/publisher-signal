"""Optional, read-only AppGoblin Free API adapter; no payment paths."""
import json
import os
import re
from geo_batch import summarize_history, SHARED_GATE, FreeQuotaStop
from urllib.parse import quote
from urllib.request import HTTPRedirectHandler, Request, build_opener
from urllib.error import HTTPError, URLError

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

ROUTES = {
    "summary": "",
    "sdk_scan": "/sdks",
    "weekly_global_estimates": "/global-metrics-history",
    "charts": "/ranks",
    "country_history": "/country-metrics-history",
}
METRIC_FIELDS = {
    "installs": "Store historical installs",
    "rating_count": "Store rating count",
    "monthly_active_users": "Estimated monthly active users",
    "mau": "Estimated monthly active users",
    "monthly_installs": "Estimated monthly installs",
    "installs_weekly": "Estimated weekly installs",
    "weekly_installs": "Estimated weekly installs",
    "installs_monthly": "Estimated monthly installs",
    "weekly_active_users": "Estimated weekly active users",
    "monthly_ad_revenue": "Estimated monthly ad revenue (USD)",
    "monthly_iap_revenue": "Estimated monthly IAP revenue (USD)",
}

def signals(store_id, token=None, confirmed=False, retrieve=None):
    url=f"https://appgoblin.info/apps/{quote(store_id,safe='')}"
    if not re.fullmatch(r"(?:[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+|[0-9]{5,15})",store_id):
        return {"status":"exact_app_id_required"}
    if token is None:
        token=os.environ.get("APPGOBLIN_API_KEY","")
        confirmed=os.environ.get("APPGOBLIN_FREE_APPROVED")=="1"
    if not confirmed or not token:
        return {"status":"disabled","source":url}
    if not re.fullmatch(r"[A-Za-z0-9._~-]{12,256}",token):
        return {"status":"invalid_secret","source":url}
    retrieve=retrieve or get
    result={"status":"ok","source":url,"summaries":{},"calls":0,"errors":[]}
    for label,suffix in ROUTES.items():
        if label=="country_history":
            summary=result["summaries"].get("summary",{})
            weeks=result["summaries"].get("weekly_global_estimates",{}).get("weeks",[])
            if not (summary.get("ad_supported") is True or summary.get("metrics",{}).get("Estimated monthly ad revenue (USD)",0)>0
                    or any(w.get("Weekly Ad Revenue",0)>0 for w in weeks)):
                continue
        result["calls"]+=1
        try:
            obj=retrieve(store_id,suffix,token)
            if label=="summary" and (not isinstance(obj,dict) or str(obj.get("store_id"))!=store_id):
                raise ValueError("AppGoblin response does not match the requested app.")
            result["summaries"][label]=extract_summary(obj,label)
        except HTTPError as e:
            result["errors"].append(f"{label}: HTTP {e.code}")
            result["status"]="partial" if result["summaries"] else "unavailable"
            if e.code in {401,402,403,429}:
                break
        except FreeQuotaStop as e:
            # A quota stop before network is not an actual provider call.
            result["calls"]-=1
            result["errors"].append(f"{label}: {e}")
            result["status"]="partial" if result["summaries"] else "unavailable"
            break
        except (URLError, TimeoutError, ValueError):
            result["errors"].append(f"{label}: source unavailable")
            result["status"]="partial" if result["summaries"] else "unavailable"
            break
    return result

def get(ident,suffix,token):
    # Only documented eligible GET routes. No top-up or paid route.
    if suffix not in ROUTES.values():raise ValueError("Unsupported free API route")
    req=Request(f"https://appgoblin.info/api/v1/apps/{quote(ident,safe='')}{suffix}",
                headers={"Authorization":"Bearer "+token,"Accept":"application/json"},method="GET")
    with SHARED_GATE.request():
        try:
            with build_opener(NoRedirect()).open(req,timeout=12) as handle:
                SHARED_GATE.observe_headers(handle.headers)
                cap=8_000_000 if suffix==ROUTES["country_history"] else 1_500_000
                raw=handle.read(cap+1)
                if len(raw)>cap:raise ValueError("Response exceeds byte budget")
                return json.loads(raw)
        except HTTPError as e:
            SHARED_GATE.observe_error(e)
            raise

def extract_summary(obj,label):
    """Process recognized fields only, never treat a missing field as zero."""
    if label=="weekly_global_estimates":
        fields=("weekly_installs","weekly_active_users","weekly_ad_revenue","weekly_iap_revenue")
        rows=[]
        if isinstance(obj,list):
            for item in obj:
                if not isinstance(item,dict) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(item.get("week_start",""))[:10]):
                    continue
                row={"Week beginning":item["week_start"][:10]}
                for key in fields:
                    v=item.get(key)
                    if type(v) in {int,float} and 0<=v<10**13:
                        row[key.replace("_"," ").title()]=v
                for key in ("average_rating","rating"):
                    v=item.get(key)
                    if type(v) in {int,float} and 0<v<=5:
                        row["Average Rating"]=v
                        break
                if len(row)>1: rows.append(row)
        return {"recognized":bool(rows),"weeks":sorted(rows,key=lambda v:v["Week beginning"],reverse=True)[:10]}
    if label=="country_history":
        row=summarize_history("",obj)
        # Keep only derived comparable-country aggregates, not raw country histories.
        return {k:row.get(k) for k in ("top_country","estimated_installs","share_of_comparable_tracked_country_installs_pct",
            "comparable_countries","tracked_countries","missing_countries","window_start","window_end_exclusive","data_as_of","status","reason")}
    if label=="charts":
        accepted={"IN":"India","ID":"Indonesia","VN":"Vietnam","TH":"Thailand",
                  "PH":"Philippines","MY":"Malaysia","JP":"Japan","KR":"South Korea",
                  "BR":"Brazil","MX":"Mexico","US":"United States"}
        ranks={}
        for row in obj if isinstance(obj,list) else []:
            if not isinstance(row,dict): continue
            country=accepted.get(str(row.get("country","")).upper())
            rank=row.get("best_rank")
            if country and type(rank) is int and 1<=rank<=100:
                ranks[country]=min(rank,ranks.get(country,100))
        return {"recognized":bool(ranks),"markets":ranks,
                "interpretation":"Best chart position over the provider’s historical window; not traffic share, impression volume, or current rank."}
    if not isinstance(obj,dict):
        return {"recognized":False}
    nested=[obj]+[obj[k] for k in ("app","data","metrics","app_metrics") if isinstance(obj.get(k),dict)]
    if label=="summary":
        gathered={}
        for item in nested:
            for key,desc in METRIC_FIELDS.items():
                value=item.get(key)
                if type(value) in {int,float} and 0 <= value < 10**13:
                    gathered[desc]=value
            for key in ("average_rating","rating"):
                value=item.get(key)
                if type(value) in {int,float} and 0<value<=5:
                    gathered["Store average rating"]=value
        return {"recognized":bool(gathered),"metrics":gathered,
                "app_name":next((item[key].strip()[:150] for item in nested for key in ("app_name","name","title")
                                 if isinstance(item.get(key),str) and item[key].strip()),None),
                "category":next((item[key].strip()[:80] for item in nested for key in ("app_category","category")
                                 if isinstance(item.get(key),str) and item[key].strip()),None),
                "ad_supported":next((item["ad_supported"] for item in nested if type(item.get("ad_supported")) is bool),None),
                "market_status":next((str(item["market_status"]).upper() for item in nested if str(item.get("market_status","")).upper() in {"PUBLISHED","REMOVED"}),None)}
    if label=="sdk_scan":
        cats=obj.get("company_categories")
        detections={}
        if isinstance(cats,dict):
            for label,companies in cats.items():
                if not re.search(r"mediation|ad network",label,re.I) or not isinstance(companies,dict):
                    continue
                detections[label]=list(companies)[:10]
        return {"recognized":bool(detections),"detections":detections,"ad_vendor_count":len({name for category,companies in cats.items() if isinstance(companies,dict) and re.search(r"mediation|ad network",category,re.I) for name in companies}) if isinstance(cats,dict) else 0,"interpretation":"Detected code does not establish live mediation or serving."}
    return {"recognized":False,"interpretation":"Weekly modeled values are not publisher-reported traffic."}
