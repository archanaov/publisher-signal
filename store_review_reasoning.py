"""Current exact-store ad UX evidence; derived public app-level signals only.
No reviewer names, quotes, identifiers or page bodies are retained or sent.
A dated reviewed complaint is a test hypothesis, never a causal diagnosis.
"""
import re
from datetime import date, datetime
from urllib.parse import urlsplit,parse_qs

_MONTH=r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
_DATES=re.compile(r"(?im)^[ \t]*("+_MONTH+r"\s+\d{1,2},?\s+20\d{2}|\d{1,2}\s+"+_MONTH+r"\s+20\d{2})[ \t]*$")
_ADS=re.compile(r"\b(?:ads?|adverts?|advertisements?|advertising)\b",re.I)
# Acquisition advertising outside the app is not its publisher-side inventory.
# Scope this exclusion to the complaint sentence, preserving separate in-app issues.
_EXTERNAL_ACQUISITION=re.compile(r"\b(?:ads? (?:for|promoting) (?:this|the|your|their|that) (?:app|game)|advertis(?:ed|ing|ements?) (?:to me )?for (?:this|the|your|their|that) (?:app|game)|(?:retarget(?:ing|ed)|re[- ]?engagement) ads?|(?:ads?|advertis\w+)\b[^.!?]{0,90}\b(?:on (?:other|every other) apps?|on social media|on other games?|elsewhere|outside (?:this|the) (?:app|game)))\b",re.I)
_POSITIVE=re.compile(r"\b(?:ads? (?:are|is) not (?:annoying|intrusive|disruptive)|no (?:issues?|problems?) with (?:the )?ads|ads? (?:do not|don't|don’t) (?:interrupt|annoy|disrupt)|no longer (?:see|have|experience|hear)|not (?:too many|loud|intrusive))\b",re.I)
_RESOLVED=re.compile(r"\b(?:we (?:have |already )?(?:fixed|resolved|removed|corrected)|(?:issue|problem|bug) (?:has been|is now|was) (?:fixed|resolved|corrected))\b",re.I)
_ACK=re.compile(r"\b(?:feedback|concern|sorry|apologi[sz]\w*|thank\w*|understand|report\w*|appreciate|we (?:know|recognize|recognise))\b",re.I)

# Each symptom is deliberately different: creative audio behavior, dismissible
# layouts, frequency, delivery performance, and creative suitability require
# different safeguards and success metrics. Phrases are classifier rules, not
# diagnosis or product-specific app templates.
FAMILIES={
 "audio":{
    "label":"autoplay ad sound",
    "symptom":r"\b(?:autoplay|auto[- ]play(?:ing)?|plays? automatically|unexpected (?:sound|audio)|loud|sound|audio|mute[d]?)\b",
    "complaint":r"\b(?:silent|quiet|loud|unwanted|don't want|don’t want|do not want|without permission|can't mute|cannot mute|won't mute|interrupt\w*|disrupt\w*|annoy\w*|unexpected|disturb\w*|concern\w*)\b",
    "capability":"Creative audio controls and incremental demand",
    "action":"test approved brand, agency and programmatic creatives on eligible existing placements while preserving audio controls and ad frequency",
    "metric":"net revenue per eligible request, unwanted audio complaints, creative rejection, task completion and retention",
 },
 "dismissal":{
    "label":"hard-to-close or interruptive ads",
    "symptom":r"\b(?:hard to close|can't close|cannot close|can’t close|won't close|won’t close|unable to (?:close|dismiss)|cannot dismiss|can't dismiss|ad[s]? (?:won't|won’t) go off|clicks to get through|multiple (?:clicks|taps) to close|accidental clicks?|opens? (?:my |the )?browser|closeable|close button|impossible to close|forced to watch|ads? cover\w*)\b",
    "complaint":r"\b(?:hard|can't|can’t|cannot|won't|won’t|unable|forced|impossible|annoy\w*|interrupt\w*|accidental|clicks to get through|closeable|opens? (?:my |the )?browser|cover\w*)\b",
    "capability":"Dismissible, low-interruption creative demand",
    "action":"test eligible brand, agency and programmatic demand with approved dismissible creatives, leaving placement and ad frequency unchanged",
    "metric":"net revenue per eligible request, accidental-click and ad-dismissal complaints, task completion and retention",
 },
 "frequency":{
    "label":"ad frequency feedback",
    "symptom":r"\b(?:too many ads|so many ads|constant ads|nonstop ads|ads? (?:after |on )?every (?:click|tap|screen|action|time)|ads? after each (?:click|tap|screen|action)|ads? every few|ads? (?:are )?too frequent|ad frequency|too much advertising)\b",
    "complaint":r"\b(?:too many|so many|constant|nonstop|every|too frequent|too much|annoy\w*|interrupt\w*|unbearable|disrupt\w*)\b",
    "capability":"Yield per existing request, not more ads",
    "action":"test incremental brand, agency and programmatic demand at the existing ad cadence, keeping placement and frequency fixed",
    "metric":"net revenue per existing eligible request, total revenue per active user, impressions per active user, task completion and retention",
 },
 "delivery":{
    "label":"ad delivery performance feedback",
    "symptom":r"\b(?:crash(?:es|ed|ing)?|freez(?:es|ing|e)|lag(?:ging|gy)?|ANRs?|slow load(?:ing)?|slow(?:s|ed|ing)? down|load(?:s|ed|ing)? slowly|takes too long to load)\b",
    "complaint":r"\b(?:crash(?:es|ed|ing)?|freez(?:es|ing|e)|lag(?:ging|gy)?|ANRs?|slow(?:ly|s|ed|ing)?|takes too long)\b",
    "capability":"Controlled ad-delivery and lightweight integration test",
    "action":"test compatible additional demand through a lightweight integration with existing ad frequency and eligibility unchanged",
    "metric":"net revenue per eligible request, ad load and show rates, crash and ANR rates, task completion and retention",
 },
 "creative_quality":{
    "label":"ad suitability feedback",
    "symptom":r"\b(?:misleading|inappropriate|offensive|scam(?:s|my)?|unwanted gambling|explicit ads?|unsafe|deceptive)\b",
    "complaint":r"\b(?:misleading|inappropriate|offensive|scam(?:s|my)?|unwanted|explicit|unsafe|deceptive|concern\w*)\b",
    "capability":"Approved advertiser and creative-quality controls",
    "action":"test permitted brand, agency and programmatic demand using the publisher's current creative review and category restrictions",
    "metric":"net revenue per eligible request, creative rejection and complaint rates, ad quality and retention",
 },
}


def _calendar(raw):
    raw=raw.replace(',', '')
    for fmt in ('%B %d %Y','%b %d %Y','%d %B %Y','%d %b %Y'):
        try:return datetime.strptime(raw,fmt).date()
        except ValueError:pass
    return None

def _norm(text):return ' '.join(re.findall(r'\w+',str(text).casefold()))

def _families(text, *, reply=False):
    hits=set()
    # Do not join unrelated complaint clauses across a user's review; keep the
    # ad context local to the same or immediately adjacent sentence.
    sent=[s.strip() for s in re.split(r"(?<=[.!?])\s+|[\r\n]+",text) if s.strip()]
    for n,s in enumerate(sent):
        if len(s)>650 or not _ADS.search(s) or _POSITIVE.search(s) or _EXTERNAL_ACQUISITION.search(s):continue
        local=' '.join(sent[max(0,n-1):n+2])
        # A different issue later in the review cannot establish ad causation.
        for family,spec in FAMILIES.items():
            if not re.search(spec['symptom'],s,re.I):continue
            if reply or re.search(spec['complaint'],local,re.I):hits.add(family)
    return hits

def review_evidence(text,publisher,source,today=None):
    """Read the bounded reviews section and exact publisher response labels.
    Recent dated evidence and explicit same-symptom acknowledgment outrank a
    single anonymous complaint. No PII leaves this function.
    """
    current=today or date.today();owner=_norm(publisher)
    if not owner or len(owner)<3:return []
    start=re.search(r"\bRatings and reviews\b|\bUser reviews\b|\bRatings & Reviews\b",str(text or ''),re.I)
    if not start:return []
    section=re.split(r"\b(?:See all reviews|What[’']s new|App support|About the developer|Similar apps|Similar games|More by|Data safety)\b",text[start.end():],maxsplit=1,flags=re.I)[0][:14000]
    matches=list(_DATES.finditer(section))[:16]
    pairs=[];prior_review=None
    for n,m in enumerate(matches):
        stamp=_calendar(m.group(1))
        if not stamp:continue
        # In Play's exact page, an official publisher reply appears after
        # review-helpfulness controls, immediately before a response date.
        # Never accept a quoted publisher mention inside review prose.
        prefix=section[matches[n-1].end():m.start()] if n else ''
        preceding_lines=[_norm(line) for line in prefix[-400:].splitlines() if _norm(line)]
        actual_reply=bool(n and preceding_lines and preceding_lines[-1]==owner and re.search(r"Did you find this (?:review )?helpful|people found this (?:review )?helpful",prefix,re.I))
        body=section[m.end():matches[n+1].start() if n+1<len(matches) else len(section)]
        body=re.split(r"\b(?:Did you find this (?:review )?helpful|\d+ people found this (?:review )?helpful|Flag inappropriate)\b",body,1,flags=re.I)[0].strip()[:1200]
        # Future/old posts are not current evidence; old reviews never
        # become current solely because they were re-read today.
        if actual_reply:
            if prior_review is not None and prior_review['date']<=stamp<=current and (current-stamp).days<=180 and _ACK.search(body):
                acknowledged=_families(body,reply=True)&prior_review['families']
                if _RESOLVED.search(body):prior_review['resolved']|=acknowledged
                else:prior_review['ack']|=acknowledged
            prior_review=None
            continue
        if not 0<=(current-stamp).days<=180:
            prior_review=None;continue
        hits=_families(body)
        prior_review={'date':stamp,'families':hits,'key':_norm(body),'ack':set(),'resolved':set()}
        if hits:pairs.append(prior_review)
    findings=[]
    for family in FAMILIES:
        selected={}
        for row in pairs:
            if family not in row['families'] or family in row['resolved'] or not row['key']:continue
            # A provider may duplicate or truncate the same review in its
            # extract. Count at most one report per date instead of inflating
            # a complaint into independent corroboration.
            k=row['date']
            old=selected.get(k)
            if old is None or family in row['ack']:selected[k]=row
        if not selected:continue
        rows=list(selected.values());ack=any(family in r['ack'] for r in rows)
        if not ack and len(rows)<2:continue
        findings.append(dict(family=family,report_count=len(rows),publisher_acknowledged=ack,latest_date=max(r['date'] for r in rows).isoformat(),source=source))
    return findings


def merge_review_evidence(*groups):
    """Re-reading the same store page never adds its reports together."""
    out={}
    for group in groups:
        for entry in group or ():
            family=entry.get('family')
            if family not in FAMILIES:continue
            prior=out.get(family)
            if not prior:out[family]=dict(entry);continue
            # Keep the evidence provenance of the acknowledged report / largest
            # independent sample; never sum potentially overlapping sources.
            stronger=max((prior,entry),key=lambda e:(bool(e.get('publisher_acknowledged')),e.get('report_count',0),e.get('latest_date','')))
            out[family]=dict(stronger)
    return list(out.values())


def _exact_play_id(url):
    try:
        p=urlsplit(url or '')
        if p.scheme!='https' or p.netloc!='play.google.com' or p.path!='/store/apps/details':return None
        ids=parse_qs(p.query).get('id',[])
        return ids[0] if len(ids)==1 else None
    except (ValueError,TypeError):return None


def review_opportunities(identity):
    current=date.today();results=[]
    expected=identity.get('store_id') or _exact_play_id(identity.get('source'))
    if not expected or _exact_play_id(identity.get('source'))!=expected:return []
    for e in identity.get('review_ad_evidence',[]):
        family=e.get('family');spec=FAMILIES.get(family)
        if not spec or _exact_play_id(e.get('source'))!=expected:continue
        try:age=(current-date.fromisoformat(e['latest_date'])).days
        except (KeyError,TypeError,ValueError):continue
        if not 0<=age<=180:continue
        ack=e.get('publisher_acknowledged') is True; count=e.get('report_count',0)
        if type(count) is not int or count<1 or (not ack and count<2):continue
        results.append({**e,**spec,'priority':(95 if ack else 91)+min(max(0,count-1),1)})
    return results
