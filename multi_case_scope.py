"""Conservative attribution for explicitly enumerated cross-app case studies."""
import re, unicodedata

def norm(s):
    return " ".join(re.findall("[a-z0-9]+",unicodedata.normalize("NFKD",s).encode("ascii","ignore").decode().lower()))

def same_app(app,name):
    # Store subtitles are descriptive, not app names. Do not collapse editions.
    brand=norm(re.split(r"[:|]|\s+[-–—]\s+",app,1)[0]).replace(" ","")
    name=norm(name).replace(" ","")
    return len(brand)>=7 and (brand==name or (brand.endswith("lock") and name==brand+"er"))

def multi_scope(identity,title,body,website_rows,ident,proof=None):
    """None means not a detected multi-app case. Empty string means hold.

    Only explicit enumeration + a named experiment paragraph is actionable;
    no cross-app outcomes, adjacent unrelated format or portfolio-wide figures.
    """
    lists=re.findall(r"\b(?:on|including|such as|across)\s+([A-Z][A-Za-z0-9 ]{3,45}),\s+([A-Z][A-Za-z0-9 ]{3,45}),?\s+and\s+(?:other|several other|additional)\s+(?:apps|titles|games)\b",body)
    if not lists:return None
    names=list(dict.fromkeys(n.strip() for pair in lists for n in pair))
    target=[n for n in names if same_app(identity.get("app",""),n)]
    if len(target)!=1:return ""
    target=target[0]
    # Either exact named owner in the case, or explicit creator continuity:
    # two-word founder's name in official exact-package legal owner statement.
    owner=norm(identity.get("publisher",""))
    owner_ok=len(owner.replace(" ",""))>=5 and all((" "+owner+" ") in (" "+norm(x)+" ") for x in (title,body))
    if not owner_ok:
        founders=re.findall(r"([A-ZÀ-ÖØ-Ý][\wÀ-ÿ'-]+\s+[A-ZÀ-ÖØ-Ý][\wÀ-ÿ'-]+),\s*(?:Founder and CEO|CEO and Founder) of\s+([A-Z][\w.-]+)",body)
        for person,prior in founders:
            if norm(prior) not in norm(title):continue
            for row in website_rows:
                raw=row.get("_text","")
                # Source provenance comes from the exact store-linked site lane.
                if not ident or not re.search(r"(?<![\w.])"+re.escape(ident)+r"(?![\w.])",raw):continue
                legal=re.search(r"(?:legal company name|owner and data controller)\s*:\s*([^\n.]{4,150})",raw,re.I)
                if legal and norm(person) in norm(legal[1]) and owner and owner in norm(legal[1]):
                    owner_ok=True
                    if proof is not None and row.get("url"):proof.append(row["url"])
    if not owner_ok:return ""
    # Capture named experiment paragraphs, excluding introductory app list and
    # any paragraph switching app or discussing global/portfolio-wide rollout.
    target_re=r"\b"+r"\s*".join(map(re.escape,target.split()))+r"(?:['’]s)?\b"
    rival=[r"\b"+r"\s*".join(map(re.escape,n.split()))+r"\b" for n in names if n!=target]
    paragraphs=re.split(r"\n\s*\n",body)
    selected=[]
    # A source may misspell a previously explicitly enumerated app by one
    # character. Permit only a uniquely identified, same-length named app
    # in a controlled intervention paragraph, never a generic fuzzy alias.
    def near_named_experiment(p):
        mentions=re.findall(r"\b(?:its|their)\s+([A-Z][A-Za-z0-9 ]{4,45}?)\s+app\b",p)
        t=norm(target).replace(" ","")
        for mention in mentions:
            m=norm(mention).replace(" ","")
            if len(t)<9 or len(m)!=len(t) or sum(x!=y for x,y in zip(m,t))!=1:continue
            if any(norm(n).replace(" ","")==m for n in names if n!=target):continue
            if re.search(r"\b(?:half|control group|randomly assigned|A/B test)\b",p,re.I) and re.search(r"\brewarded ads?\b",p,re.I):
                return True
        return False
    for idx,p in enumerate(paragraphs):
        if not re.search(target_re,p,re.I) and not near_named_experiment(p):continue
        if any(re.search(x,p,re.I) for x in rival):continue
        if re.search(r"\b(?:other apps|across (?:their|its|all) apps|seven of its eight apps)\b",p,re.I):continue
        if not re.search(r"\b(?:test\w*|experiment\w*|ads?|ad format|revenue|retention|lock screen)\b",p,re.I):continue
        selected.append(p)
        # A separate immediately following paragraph can be included only
        # when it explicitly measures the same reward format and combined
        # subscription/ad revenue, not a new title or a portfolio-wide test.
        if idx+1<len(paragraphs) and re.search(r"\brewarded ads?\b",p,re.I) and re.search(r"\b(?:half|control group|randomly assigned|A/B test)\b",p,re.I):
            q=paragraphs[idx+1]
            if not any(re.search(x,q,re.I) for x in rival) and not re.search(r"\b(?:another|other|different|separate|portfolio|across apps)\b",q,re.I) and re.search(r"\brewarded ads?\b",q,re.I) and re.search(r"\b(?:overall|combined|total) revenue\b",q,re.I) and re.search(r"\b(?:subscription and ads? revenue|ad and subscription revenue|subscription and advertising revenue)\b",q,re.I):
                selected.append(q)
    if not selected:return ""
    # Do not promote a mere mention without named intervention and evidence.
    scope="\n\n".join(selected)
    if not re.search(r"\b(?:test\w*|experiment\w*)\b",scope,re.I) and not (re.search(r"\b(?:half|control group|randomly assigned)\b",scope,re.I) and re.search(r"\brewarded ads?\b",scope,re.I) and re.search(r"\b(?:overall|combined|total) revenue\b",scope,re.I)):return ""
    return scope
