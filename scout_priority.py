"""Evidence-based, deterministic prioritization. No network or persistence."""
from datetime import date
from urllib.parse import urlsplit
import gtm_scout_feed as feed

# Authorizations are a clue about inventory supply, never proof of spend.
KINDS = {
    "New publisher-domain authorization": ("supply", 82, "new publisher supply declaration"),
    "New exact app-domain authorization": ("supply", 84, "new supply declaration"),
    "New direct app-ads authorization": ("supply", 82, "new supply declaration"),
    "Official dated monetization appointment": ("people", 83, "named monetization appointment"),
    "Recent official commercial news": ("strategy", 80, "official commercial news"),
    "Observed chart rise": ("growth", 75, "observed chart growth"),
    "Verified recent release": ("launch", 70, "new ad-supported release"),
    "Recent verified release": ("launch", 70, "new ad-supported release"),
    "Verified app discovery": ("discovery", 57, "ad-supported app discovery"),
    "New relevant opening (first seen)": ("people", 60, "open monetization role"),
    "Current relevant opening (first seen)": ("people", 55, "open monetization role"),
}

def kind_info(x):
    kind=x.get("kind")
    if kind=="Verified app discovery" and feed.actionable(x):
        info={"reported_numeric_growth":("growth",76,"reported app growth"),
              "reported_launch":("launch",70,"reported app launch")}
        if x.get("discovery_event") in info:return info[x["discovery_event"]]
    return KINDS.get(kind,("unknown",0,"unclassified"))

def age(x,today):
    try:
        return (today-date.fromisoformat((x.get("publication_date") or x.get("observed",""))[:10])).days
    except (ValueError,TypeError):return 999

def origin(x):
    # Paths and queries on one source are not independent corroboration.
    host=(urlsplit(x.get("source","")).hostname or "").lower()
    return host.removeprefix("www.")

def evaluate(x, signals=(), *, bundle="", today=None):
    today=today or date.today()
    own=feed.publisher_key(x.get("company"))
    exact=bundle or x.get("bundle","")
    family,base,label=kind_info(x)
    days=age(x,today)
    points=base+(12 if 0<=days<=7 else 5 if 8<=days<=14 else 0)
    if days<0:points-=25
    if exact:points+=8
    families={family};origins={origin(x)};support=[]
    # Same-publisher signals may support the prospect; another app's
    # evidence must not be attributed to the app selected for research.
    # Generic discovery, same event family or same source never adds points.
    for other in sorted(signals,key=lambda y:(age(y,today),-kind_info(y)[1])):
        if not own or feed.publisher_key(other.get("company"))!=own:continue
        if not feed.actionable(other) or not feed.fresh_signal(other,today):continue
        if feed.appointment_pending(other,today) or other.get("effective_month","")>today.isoformat()[:7]:continue
        ob=other.get("bundle","")
        if ob and (not exact or ob!=exact):continue
        f,_,why=kind_info(other)
        host=origin(other)
        if f in families or f in {"unknown","discovery"} or not host or host in origins:continue
        families.add(f);origins.add(host);support.append(why+(" (publisher-level)" if not ob else ""))
    points+=min(36,18*len(support))
    if not exact:points-=18
    upcoming=feed.appointment_pending(x,today) or bool(x.get("effective_month","")>today.isoformat()[:7])
    if upcoming:points-=12
    reason=label
    if support:reason+=" + "+" + ".join(support[:2])
    if not exact:reason+="; identify exact app first"
    if upcoming:reason+="; confirm start date before contacting"
    if days<0:reason+="; future-dated evidence remains unconfirmed"
    elif days>14:reason+="; older signal"
    return {"score":points, "reason":reason, "corroborated":bool(support),
            "priority":"High" if points>=94 else "Medium" if points>=77 else "Research first",
            "next_action":"Identify exact app and confirm active ad inventory" if not exact else
            "Verify appointment start and qualify app audience" if upcoming else
            "Qualify audience, active inventory and best monetization opportunity",
            "age":days}
