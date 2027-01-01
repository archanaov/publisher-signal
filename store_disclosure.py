"""Read exact-store metadata disclosures without inheriting adjacent apps or reviews.

Positive badges only. Missing labels remain unknown, not evidence of an ad-free app.
Localized badge labels are common on public Google Play listings.
"""
import re

# Verified store badge spellings (EN, FR, ES, ID). Do not treat prose
# mentioning "ads" or third-party listings as a disclosure.
ADS=r"(?:contains[\s*_\-]+ads|contient des annonces|contiene anuncios|berisi iklan)"
IAP=r"(?:in[- ]app purchases|achats via l['’]appli(?:cation)?|compras en la aplicación|pembelian dalam aplikasi)"
ABOUT=r"(?:About this (?:app|game)|À propos (?:de l['’]application|du jeu)|Acerca de (?:esta app|este juego|la aplicación)|Tentang (?:aplikasi|game) ini)"
AFTER=r"(?:Data safety|Ratings and reviews|User reviews|Ratings & Reviews|Similar apps|Similar games|More by|About the developer|App support|What[’']s new|Notes et avis|Sécurité des données|Applications similaires|Notas y reseñas|Calificaciones y opiniones|Seguridad de los datos|Apps similares|Rating dan ulasan|Keamanan Data|Aplikasi serupa|Game serupa|Tentang developer)"
def before_unrelated(text):
    return re.split(r"\b"+AFTER+r"\b",text,1,flags=re.I)[0]

def header(text):
    # Read the main listing header, not the app description, comments or
    # recommendations. Support both flattened HTML and markdown snippets.
    first=re.split(r"\b(?:"+ABOUT+"|"+AFTER+r")\b",text[:12000],1,flags=re.I)[0]
    return first

def _positive(pattern, text):
    for match in re.finditer(r"\b"+pattern+r"\b",text,re.I):
        before=text[max(0,match.start()-100):match.start()]
        after=text[match.end():match.end()+60]
        # Negative or quoted narrative does not constitute a positive badge.
        same= re.split(r"[.!?\n]",before)[-1]
        if re.search(r"\b(?:no|not|never|without|doesn't|does not|doesn’t|doesn't currently|sans|pas de|sin|tidak|bukan)\s*$|\b(?:other apps?|another app)\b",same,re.I):continue
        if re.search(r"^\s*(?:\?|only (?:in|for)\b|in other apps\b|are (?:not|disabled|unavailable)\b|not (?:supported|available)\b)",after,re.I):continue
        return True
    return False

def store_badges(text):
    h=header(text)
    return {"ads_disclosed":_positive(ADS,h),"iap_disclosed":_positive(IAP,h)}

def iap_in_primary(text):
    # The app's own description can explicitly disclose IAP, including
    # the Apple metadata fallback, but never borrow a review or related app.
    return _positive(IAP,before_unrelated(text))


def child_audience_disclosed(text):
    """Conservative exact-listing audience evidence. Everyone/4+ content
    rating, navigation's Kids tab, generic family suitability and isolated
    review text do not establish a child-directed product. Explicit child
    usage/design or a scoped Play Families-policy badge warrants a hold
    until eligible audience and supplier compliance are confirmed.
    """
    body=str(text or "")
    own=before_unrelated(body)
    about=re.search(r"\b"+ABOUT+r"\b",own,re.I)
    if about:own=own[about.end():]
    # Titles and actual description may refer to adult tools for a child;
    # distinguish an end-user educational/game experience from mere mention.
    child=r"(?:toddlers?|preschoolers?|young children|small children|children|kids)"
    direction=(r"\b(?:designed|created|made|built|intended|developed)\s+(?:specifically |especially )?(?:for |to help )"+child+r"\b|"
               r"\b(?:learn(?:ing)?|educational|flashcards?|puzzles?|games?|stories|play)\b[^.!?\n]{0,36}\bfor\s+"+child+r"\b|"
               r"\b(?:for|ages?)\s+(?:kids|children)\s+(?:aged?\s+|ages?\s+)?(?:[0-9]|under|from)\b|"
               r"\b(?:your child|toddlers|young children|preschoolers)\b[^.!?\n]{0,45}\b(?:taps?|plays?|learns?|explores?|practices?|listens?|can learn|can play)\b")
    for sentence in re.split(r"(?<=[.!?])\s+|[\n\r]+",own):
        if not re.search(direction,sentence,re.I):continue
        if re.search(r"\b(?:not|never|no longer)\s+(?:designed|intended|made|for)|\b(?:another|other|similar) (?:app|game)|\b(?:parental control|monitor your child|monitor child|track your child)\b",sentence,re.I):continue
        return True
    # The explicit affirmative badge can occur in Data safety, beyond the
    # description. It must be in the primary listing's own safety section,
    # not a review, sibling app, advertising claim, or footer.
    safety=re.search(r"\bData safety\b",body,re.I)
    earlier=re.search(r"\b(?:Ratings and reviews|User reviews|Similar apps|Similar games|More by|About the developer)\b",body,re.I)
    if safety and (not earlier or safety.start()<earlier.start()):
        section=re.split(r"\b(?:Ratings and reviews|User reviews|Similar apps|Similar games|More by|About the developer|App support|What[’']s new)\b",body[safety.end():],maxsplit=1,flags=re.I)[0][:5000]
        if _positive(r"committed to follow the Play Families Policy",section):return True
    # Official Apple badge, not the unrestricted age/content rating.
    if _positive(r"Made for Kids",header(body)):return True
    return False


def merge_ad_disclosure(existing, incoming):
    """Track the source of the positive badge, not just identity quality.

    A freshly read identity does not turn a search-preview-only ad badge into
    a fresh official disclosure. Absence remains unknown, neither positive
    nor an explicit negative. Preserve the strongest actual positive source.
    """
    strength={"search preview":1,"search preview only":1,"article extract":2,"official metadata":3,"page text":3}
    candidates=[]
    for item in (existing,incoming):
        if item.get("ads_disclosed"):
            mode=item.get("ad_disclosure_mode") or item.get("store_read_mode")
            candidates.append((strength.get(mode,2),mode))
    if not candidates:return {"ads_disclosed":False,"ad_disclosure_mode":None}
    return {"ads_disclosed":True,"ad_disclosure_mode":max(candidates,key=lambda pair:pair[0])[1]}
