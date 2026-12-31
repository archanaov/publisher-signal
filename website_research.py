"""Store-linked first-party navigation using the existing public fetch provider.
No guessed paths, private addresses, cross-site crawling, or persistent page copies.
"""
import re
from urllib.parse import urljoin, urlsplit, parse_qs

LINKS=re.compile(r'\[([^]\n]{1,180})\]\((https?://[^)\s]+|/[^)\s]*)\)',re.I)
NAV=re.compile(r'\b(?:advertis\w*|monetiz\w*|media kit|newsroom|press|news|blog|investor\w*|games|apps|products?|features?|faq|help|about|notices?|announcements?|end of service|closure|shutdown|case studies|privacy|support)\b',re.I)
SITE_ROLE=re.compile(r'\b(?:developer website|publisher website|official website|app support website|public website|website|visit website)\b',re.I)
PRIVACY_ROLE=re.compile(r'privacy(?: policy| notice)?\b',re.I)
SUPPORT_ROLE=re.compile(r'(?:app |developer )?support(?: website)?\b',re.I)

def public_key(raw,key):
    if not isinstance(raw,str):return None
    # Store links sometimes use Google's public redirect wrapper. Use the exact
    # declared destination, never follow arbitrary redirect parameters elsewhere.
    u=urlsplit(raw)
    if u.hostname in ('www.google.com','google.com') and u.path=='/url':
        raw=(parse_qs(u.query).get('q') or parse_qs(u.query).get('url') or [''])[0]
    result=key(re.sub(r'^http:', 'https:', raw, flags=re.I))
    if result:
        host=urlsplit(result).hostname or ""
        if any(host==d or host.endswith("."+d) for d in ("linkedin.com","facebook.com","instagram.com","twitter.com","x.com","tiktok.com","youtube.com","youtu.be")):return None
    return result

def store_links(text,key):
    links=[]
    raw_links=list(LINKS.findall(text))
    raw_links+=re.findall(r'(Developer Website|Publisher Website|Official Website|Website|App Support|Privacy Policy)\s*[:\n]\s*(https?://[^\s<>]+)',text,re.I)
    for label,url in raw_links:
        label=re.sub(r'[\*_]','',label).strip()
        role='website' if SITE_ROLE.search(label) else 'privacy' if PRIVACY_ROLE.search(label) else 'support' if SUPPORT_ROLE.fullmatch(label) else None
        if role is None:continue
        try:target=public_key(url,key)
        except (TypeError,ValueError):continue
        if target and target not in {r['url'] for r in links}:links.append({'url':target,'role':role})
    return sorted(links,key=lambda x:('website','support','privacy').index(x['role']))[:5]

def merge_links(*groups):
    out={}
    for group in groups:
        for link in group or ():
            if link['url'] not in out or link['role']=='website':out[link['url']]=link
    return sorted(out.values(),key=lambda x:('website','support','privacy').index(x['role']))[:5]

def navigation(row,seed,key,app):
    if seed['role']!='website':return [] # shared privacy/support service is not a domain grant
    host=urlsplit(seed['url']).hostname
    if host in {"sites.google.com","docs.google.com","github.com","notion.site","drive.google.com"}:return []  # shared host; no broader path authority
    # User needs exact app/product, not an arbitrary company-wide page.
    alias=words(app.split(':')[0])
    links=[]
    for label,href in LINKS.findall(row['_text']):
        try:url=key(urljoin(row['url'],href))
        except (ValueError,TypeError):continue
        if not url or urlsplit(url).hostname!=host or url==seed['url']:continue
        if re.search(r'\b(?:login|sign in|register|account|contact us|careers|jobs|checkout|download APK)\b',label,re.I):continue
        # Prefer explicit commercial information and the exact product.
        label_words=words(label)
        if not NAV.search(label+' '+urlsplit(url).path) and not (len(alias)>=5 and alias in label_words):continue
        score=(10 if re.search(r"end of service|shut.?down|closure|wind.?down",label,re.I) else 0)+(5 if len(alias)>=5 and alias in label_words else 0)+(4 if re.search(r'advertis|monetiz|media.kit',label+' '+urlsplit(url).path,re.I) else 0)+(3 if re.search(r'news|press|investor|blog',label+' '+urlsplit(url).path,re.I) else 0)+(1 if re.search(r'faq|features|products|games|apps',label,re.I) else 0)
        links.append((score,url))
    return list(dict.fromkeys(url for _,url in sorted(links,key=lambda x:x[0],reverse=True)))[:3]

def words(text):return ' '.join(re.findall(r'\w+',str(text).casefold()))

def match_app(row,app,store_id):
    alias=words(app.split(':')[0].split('™')[0].split('®')[0]); full=words(app)
    title=words(row['title']); body=words(row['_text'])
    # Prefer exact bundle or numeric App Store identifier if the page links back.
    if store_id and len(store_id)>=5 and re.search(r"(?<![\w.])"+re.escape(str(store_id))+r"(?![\w.])",row['_text']):return True
    if len(full)>=5 and f' {full} ' in f' {title} {body} ':return True
    # Short/base title requires an exact page heading, not a casual mention.
    return len(alias)>=5 and f' {alias} ' in f' {title} ' and f' {alias} ' in f' {body} '

def product_facts(row,app,store_id,store_signals):
    if not match_app(row,app,store_id):return None
    body=row['_text']
    if re.search(r'\bprivacy policy\b|\bterms (?:of use|of service)\b',row['title'],re.I) or re.search(r'/privacy|/terms(?:/|$)',urlsplit(row['url']).path,re.I):return None
    # Privacy disclosures and generic "advertising partners" do not prove ads
    # are shown. Only an affirmative app product description qualifies.
    positive=re.search(r'\b(?:contains ads|free (?:version|tier|plan) (?:contains|includes|shows|has) (?:ads|advertisements)|free (?:version|tier|plan) is (?:ad[- ]supported|supported by (?:ads|advertising))|free (?:users|learners|players) (?:see|watch|are shown) (?:ads|advertisements)|ad[- ]supported (?:free )?(?:version|tier|plan)|watch (?:an |a video )?ad(?:s|vertisement)? to (?:get|earn|unlock|receive|revive|continue)|(?:shows|displays) (?:in[- ]app )?ads)\b',body,re.I)
    premium=bool(re.search(r"\b(?:premium|paid|subscription|subscriber|membership|subscribers)\b.{0,250}\b(?:ad[- ]free|no ads|removes? ads|skip (?:the )?ads|without ads)\b|\b(?:ad[- ]free|no ads|without ads)\b.{0,250}\b(?:premium|subscription|subscriber|membership|paid)\b",body,re.I|re.S))
    notes=store_signals(body)
    return {'source':row['url'],'ads':bool(positive or notes['placement_evidence']),'placements':notes['placement_evidence'],
            'features':notes['product_features'],'iap':notes['iap_disclosed'],'ad_free_premium':premium}


def match_seed(row_url,seeds,key):
    """Accept an exact requested page; a website landing may canonicalize
    within its same host, never across domains or from privacy/support."""
    actual=key(row_url)
    if not actual:return None
    for seed in seeds:
        if key(seed['url'])==actual:return seed
    u=urlsplit(actual)
    candidates=[]
    for seed in seeds:
        if seed['role']!='website':continue
        v=urlsplit(seed['url'])
        base=v.path.rstrip('/')
        if base.endswith('/index.html'):base=base[:-11]
        if u.hostname==v.hostname and (not base or u.path.rstrip('/')==base or u.path.startswith(base+'/')):
            candidates.append(seed)
    return max(candidates,key=lambda x:len(urlsplit(x['url']).path)) if candidates else None

# A dated service closure is a stronger signal than historical ad success.
# Never accept an SDK sunset, review, partner source, or shared host as proof.
_EOS_TITLE = re.compile(r"\b(?:end of service|shut(?:ting)? down|shutdown|wind(?:ing)? down|closure|discontinu(?:ing|ation|ed)|ceas(?:ing|e) operations)\b",re.I)
_EOS_SENTENCE = re.compile(r"\b(?:end of service(?: date)?|service (?:will )?ends?|will (?:shut down|cease operations|be discontinued)|(?:shutting|winding) down (?:the )?(?:app|platform|service))\b",re.I)
_EOS_DATE = re.compile(r"\b(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2},?\s+20\d{2}\b|\b20\d{2}-\d{2}-\d{2}\b",re.I)
_EOS_EXCLUSIONS = re.compile(r"\b(?:sdk|ad network|adapter|ad exchange|api|feature|format|offerwall|partner|campaign|legacy version|subscription tier|maintenance|beta|region|country)\b",re.I)
def lifecycle_notice(row,identity,verified=False):
    from datetime import date,datetime
    if not identity: return None
    host=urlsplit(row.get("url","")).hostname or ""
    domains={urlsplit(x.get("url","")).hostname for x in identity.get("website_links",[]) if x.get("role")=="website"}
    if not host or host in {"sites.google.com","docs.google.com","github.com","notion.site","drive.google.com","wordpress.com","blogspot.com"}:return None
    if host.removeprefix("www.") not in {x.removeprefix("www.") for x in domains if x}:return None
    title=row.get("title","");body=row.get("_text","");app=identity.get("app","")
    alias=words(re.split(r"\s+[–—|-]\s+|:|™|®",app,maxsplit=1)[0])
    if len(alias)<4 or not _EOS_TITLE.search(title) or _EOS_EXCLUSIONS.search(title):return None
    title_words=words(title)
    # The app must headline the notice, not be an incidental mention of a
    # sibling product or the parent company. Allow only exact short/full title
    # followed immediately by the closure phrase.
    if not any(re.match(r"^"+re.escape(label)+r"\s+(?:app\s+|platform\s+|service\s+)?(?:end of service|shutdown|shut down|shutting down|closure|discontinuation|discontinued|winding down|wind down|cease operations|ceasing operations)\b",title_words)
               for label in {alias,words(app)} if len(label)>=4):return None
    if f" {alias} " not in f" {words(body)} ":return None
    notice={"source":row["url"],"title":title,"date":row.get("date",""),"kind":"Official app lifecycle notice","scope":app,"exact_app":True,"monetization":False,"acquisition":False,"lifecycle_lead":True,"context_only":True,"read_mode":row.get("read_mode","search preview")}
    if not verified:return notice
    if row.get("read_mode") not in {"page text","article extract"}:return None
    # The exact app heading must state a closure. The same body sentence must
    # explicitly describe service end and an effective calendar date.
    for sentence in re.split(r"(?<=[.!?])\s+|\n+",body):
        sentence_words=words(sentence)
        labeled=bool(re.match(r"^end of "+re.escape(alias)+r" (?:app |platform )?service\b",sentence_words))
        if not (_EOS_SENTENCE.search(sentence) or labeled) or _EOS_EXCLUSIONS.search(sentence):continue
        # A generic date sentence is acceptable only under an unambiguous
        # exact-app heading and explicit subject (“the end of service date”).
        # Reject another named app/service even if intro mentions the target.
        explicit_subject=bool(re.match(r"^"+re.escape(alias)+r"\s+(?:app\s+|platform\s+|service\s+)?(?:will|is|has|ends|end of service)\b",sentence_words))
        generic_subject=bool(re.match(r"^(?:the|our) (?:end of service(?: date)?|service (?:will )?ends?)\b",sentence_words))
        if not (explicit_subject or generic_subject or labeled):continue
        if re.search(r"\b(?:not|cancelled|canceled|reversed|postponed|rumou?r|if|may|might)\b",sentence,re.I):continue
        for match in _EOS_DATE.finditer(sentence):
            value=match.group().replace(",","")
            try:
                effective=date.fromisoformat(value) if "-" in value else datetime.strptime(value,"%B %d %Y").date()
            except ValueError:continue
            if abs((effective-date.today()).days)>730:continue
            notice.update(lifecycle_end=effective.isoformat(),context_only=False)
            return notice
    return None
