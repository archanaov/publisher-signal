"""Short-lived per-session cache of completed derived briefs only.
No raw documents, keys, provider payloads or persistent database writes.
"""
from copy import deepcopy
from time import monotonic
from signal_engine import normalize

TTL=900
MAX=20
def key(target,focus,deep,economical,bookmarks_version=0):
    return (normalize(target),focus,bool(deep),bool(economical),bookmarks_version)
def get(cache,k,now=None):
    when=monotonic() if now is None else now
    rec=cache.get(k)
    if not rec:return None
    checked,brief=rec
    if when-checked>TTL:
        cache.pop(k,None);return None
    out=deepcopy(brief)
    out["cached_brief"]=True
    return out
def put(cache,k,brief,now=None):
    # Cache successful independent source results; do not retain incomplete
    # provider reads or search-provider content, and never hide a quota error.
    if not brief.get("efficient_early_exit") or brief.get("errors") or brief.get("search_blocked_status") or not brief.get("identity") or not brief.get("recommendation"):
        return False
    if (brief.get("appgoblin") or {}).get("status") not in (None,"disabled","ok"):return False
    now=monotonic() if now is None else now
    clean=deepcopy(brief)
    for row in clean.get("evidence",[]):row.pop("_text",None)
    clean.pop("contact_context_source",None)
    cache[k]=(now,clean)
    while len(cache)>MAX:cache.pop(min(cache,key=lambda v:cache[v][0]),None)
    return True
