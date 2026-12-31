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
