"""Exact-store subscription segmentation; do not infer paid or free tiers from IAP."""
import re
from urllib.parse import urlsplit,parse_qs
from store_disclosure import before_unrelated

READ_MODES={"page text","article extract","official metadata"}

def paid_ad_plan(text, app, source, mode):
    """Require paired app-branded tiers and billing evidence in the actual listing.
    A subscription manager mentioning other services, a bare 'Premium' mention,
    ads/IAP badges, or an extract about third-party add-ons is insufficient.
    A paid ad-supported tier does not rule out other free offerings.
    """
    if mode not in READ_MODES:return None
    brand=re.split(r"[:|–—]|\s+-\s+",str(app or ""),1)[0].strip()
    if len(brand)<4:return None
    name=re.escape(brand)
    main=before_unrelated(str(text or ""))[:18000]
    # Both branded plan labels must be tied to explicit ad choices. Require
    # billing evidence independently, not the phrase "with ads" alone.
    paid=r"\b(?:subscription (?:charges?|fees?|payments?|month|period)|(?:payment|subscription) automatically renews|monthly (?:subscription|billing)|paid subscription|billed monthly)\b"
    with_ads=rf"(?<!\w){name}(?:\s+[\w-]+){{0,2}}\s*(?:\(\s*)?(?:with ads|ad-supported)(?:\s*\))?\b"
    no_ads=rf"(?<!\w){name}(?:\s+[\w-]+){{0,2}}\s*(?:\(\s*)?(?:no ads|without ads|ad-free)(?:\s*\))?\b"
    # A future/retired plan does not establish currently eligible inventory.
    for pattern in (with_ads,no_ads):
        matches=list(re.finditer(pattern,main,re.I))
        if not any(not re.search(r"\b(?:formerly|previously|used to|no longer|discontinued|retired|coming soon|will (?:launch|offer|introduce)|plans? to (?:launch|offer|introduce)|not (?:available|offered))\b",
                                 main[max(0,m.start()-65):m.end()+55],re.I) for m in matches):return None
    if not re.search(paid,main,re.I):return None
    if re.search(r"\b(?:free with ads|free ad-supported (?:tier|plan)|free tier with ads)\b",main,re.I):return None
    # Subscription-tracking products can quote competing branded service plans.
    if re.search(r"\b(?:track|manage|monitor) (?:all |your |my )?(?:subscriptions|recurring payments)|subscription (?:tracker|manager|reminder)\b",main,re.I):return None
    return {"kind":"paid_ad_supported_and_ad_free_plans","source":source,
            "scope":"Exact listing describes paid ad-supported and ad-free subscription choices; other tiers and current eligible ad slots remain unverified.",
            "exceptions":bool(re.search(r"\b(?:limited (?:exceptions|exclusions)|(?:few|some|select|certain) (?:shows|titles|programming|content|channels) (?:still |will )?(?:contain|include|have|play with) ads)\b",main,re.I))}

def plan_for_identity(identity):
    item=identity.get("paid_ad_plan") or {}
    if item.get("kind")!="paid_ad_supported_and_ad_free_plans":return None
    try:
        u=urlsplit(item["source"]);ident=identity.get("store_id")
        if u.scheme!="https" or not ident:return None
        if u.hostname=="play.google.com" and u.path=="/store/apps/details" and parse_qs(u.query).get("id")==[ident]:return item
        if u.hostname=="apps.apple.com" and u.path.rstrip("/").endswith("/id"+ident):return item
    except (KeyError,ValueError,TypeError):pass
    return None

FREE_ASSUMPTION=re.compile(r"\b(?:free[- ]tier|free (?:users|players|audience)|non[- ]payers|non-paying|free engagement)\b",re.I)

def incompatible(option):
    return bool(FREE_ASSUMPTION.search(" ".join(str(option.get(k,"")) for k in ("angle","opener","case_hook"))))

def subscription_guard(message):
    """Preserve a stronger specific evidence hook while adding paid-plan eligibility."""
    if not message or re.search(r"\b(?:paid entitlements|ad-free entitlements|paid ad-free|ad-free experience)\b",message,re.I):return message
    m=re.search(r"(?:Would you be open|Open to|Worth a|Could we|Would a|Are you open|Happy to compare|Can we|Would it be worth a)[^?]*\?\s*$",message,re.I)
    if not m:return message
    return message[:m.start()].rstrip()+" Preserve ad-free entitlements. "+message[m.start():]

PLAN_TEST="Compare net ad yield on eligible paid ad-supported inventory, total revenue per subscriber, cancellation and plan conversion; keep ad load, playback and ad-free entitlements unchanged."
