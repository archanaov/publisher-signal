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
    subject=(('Ad monetization for ' if qualified else 'Advertising setup at ')+app) if app else 'Exploring your ad monetization setup'
    return {'subject':subject,'linkedin':short,'email':f"Hi {name or 'Team'},\n\n{body}\n\nBest regards,\nArchana\nTapMind",'qualified_hypothesis':qualified}
