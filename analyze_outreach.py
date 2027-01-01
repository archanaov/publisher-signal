"""Format existing evidence-selected drafts without sending or persisting contacts."""
import re


def first_name(value):
    parts=str(value or '').strip().split()
    if not parts:
        return ''
    # Do not accidentally render email addresses, URLs, or pasted contact records.
    name=parts[0]
    if len(name)>40 or not any(c.isalpha() for c in name) or not all(c.isalpha() or c in "'-’" for c in name):
        return ''
    if any(c in str(value) for c in ('@','/','\n','\r','<','>')):
        return ''
    return name


def _specific_subject(rec, app, qualified):
    """Ask about an opportunity, without asserting a live placement."""
    if not app:
        return "Exploring your ad monetization setup"
    if not qualified:
        return "Advertising setup at "+app
    if rec.get("case_exact_app"):
        angle=rec.get("angle","").casefold()
        if "regional yield" in angle:
            label="Regional ad yield"
        elif "quality-controlled" in angle:
            label="Ad yield and creative quality"
        elif "concentration" in angle or "diversification" in angle:
            label="Ad demand diversification"
        elif ("reward" in angle or angle=="historical optional feature unlock") and not ("banner" in angle or "native" in angle):
            label="Rewarded ad yield"
        elif "banner" in angle and "native" not in angle:
            label="Banner ad yield"
        elif "native" in angle:
            label="Native ad yield"
        elif "app-open" in angle:
            label="App-open ad yield"
        elif "interstitial" in angle:
            label="Interstitial ad yield"
        elif "latency" in angle or "stability" in angle or "sdk" in angle:
            label="Ad yield and app performance"
        else:
            label="Ad monetization"
        return label+" for "+app
    return "Ad monetization for "+app


def _email_with_validation(body, rec):
    """Add the selected test's measurement to email only, not LinkedIn.

    Only a proposed measurement from the decision layer is eligible. Keep
    historical or modeled source details out of the recipient-facing test.
    """
    decision=rec.get("decision") or {}
    validation=str(decision.get("validation") or "").split(" Run the comparison",1)[0].strip()
    if not validation or len(validation)>340 or not re.match(r"^(?:Compare|Measure|Track|Test|Keep|Hold|First confirm|Confirm current mediation|Randomly split)\b",validation,re.I):
        return body
    from pitch import outreach_context_allowed
    if not outreach_context_allowed(validation,"") or re.search(r"https?://|@|\d+\s*%|\b(?:our research|current gap|guarantee[ds]?)\b",validation,re.I):
        return body
    if not re.search(r"\b(?:net revenue|net yield|ad revenue|ad yield|total revenue|fill|load time|completion|retention|viewability)\b",validation,re.I):
        return body
    # Preserve the actual source-specific hook and final question, rather
    # than appending a second call invitation. Do not insert after a CTA.
    m=re.search(r"(?P<cta>(?:Would you be open|Open to|Worth a|Could we|Would a|Are you open|Happy to compare|Can we|Would it be worth a)[^?]*\?)\s*$",body,re.I)
    if not m:
        return body
    excerpt=validation.rstrip(". ")
    # Exact phrase already in body is not worth repeating.
    if excerpt.casefold() in body.casefold():
        return body
    return body[:m.start()].rstrip()+"\n\nFor the test, we could "+excerpt[0].lower()+excerpt[1:]+".\n\n"+m.group("cta")


def format_drafts(brief, contact_name=''):
    rec=brief.get('recommendation') or {}
    if rec.get('hold_outreach') or not brief.get('pitch'):
        return None
    name=first_name(contact_name)
    qualified=rec.get('level')!='qualification' and (rec.get('selected_usp') or {}).get('key')!='qualify'
    app=re.sub(r'\s+',' ',str((brief.get('identity') or {}).get('app') or '')).strip()[:110]
    # Keep the engine's actual proposal word for word; no new claims, extra CTA,
    # assumed format or invented publisher problem is introduced just for email.
    body=brief['pitch'].strip()
    short=rec.get('linkedin_opener') or body
    if brief.get('contact_context_source'):
        prefix=body.split('\n\n',1)[0]
        if not short.startswith(prefix):short=prefix+'\n\n'+short
    if name:
        short=f'Hi {name}, {short}'
    subject=_specific_subject(rec,app,qualified)
    if qualified:
        body=_email_with_validation(body,rec)
    return {'subject':subject,'linkedin':short,'email':f"Hi {name or 'Team'},\n\n{body}\n\nBest regards,\nArchana\nTapMind",'qualified_hypothesis':qualified}
