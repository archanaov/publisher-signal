"""Bounded exact App Store metadata lookup; no credentials or paid calls."""
import json
import re
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
from urllib.error import URLError

def lookup(identifier, country='US'):
    numeric=identifier.isascii() and identifier.isdigit()
    query=urlencode({'id' if numeric else 'bundleId':identifier,'country':country,'entity':'software'})
    url='https://itunes.apple.com/lookup?'+query
    with urlopen(Request(url,headers={'Accept':'application/json','User-Agent':'PublisherSignal/1.1'}),timeout=8) as response:
        raw=response.read(1_500_001)
        if len(raw)>1_500_000: raise ValueError('Apple lookup response too large')
        data=json.loads(raw)
    for app in data.get('results',[]):
        if not isinstance(app,dict) or app.get('wrapperType')!='software':continue
        if (str(app.get('trackId')) if numeric else app.get('bundleId'))!=identifier:continue
        u=urlsplit(app.get('trackViewUrl',''))
        if u.scheme!='https' or u.hostname!='apps.apple.com' or not u.path.rstrip('/').endswith('/id'+str(app['trackId'])):continue
        if not app.get('trackName') or not (app.get('sellerName') or app.get('artistName')):continue
        return app
    return None

def identity(app, store_signals, article_key):
    body=str(app.get('description') or '')[:18000]
    notes=str(app.get('releaseNotes') or '')[:1200]
    from store_disclosure import _positive, before_unrelated
    ads=_positive(r'(?:contains ads|ad.supported|supported by ads|watch an ad to)',before_unrelated(body))
    rules=store_signals(body+'\nWhat’s new\n'+notes)
    from revenue_model import paid_ad_plan
    rules['paid_ad_plan']=paid_ad_plan(body,app['trackName'],app['trackViewUrl'],'official metadata')
    site=article_key(app.get('sellerUrl') or '')
    if not site and app.get('sellerUrl','').startswith('http://'):
        site=article_key('https://'+app['sellerUrl'][7:])
    size=app.get('fileSizeBytes')
    if str(size).isdigit():rules['listing_size']=f'{int(size)/1_000_000:.1f} MB'
    # Apple does not have Google's universal Contains ads indicator.
    return {'app':app['trackName'],'publisher':app.get('sellerName') or app['artistName'],
            'source':app['trackViewUrl'],'platform':'iOS','store_id':str(app['trackId']),
            'bundle_id':app.get('bundleId'),'category':app.get('primaryGenreName'),'store_read_mode':'official metadata',
            'ads_disclosed':ads,
            'ad_disclosure_mode':'official metadata' if ads else None,
            'official_sites':(urlsplit(site).hostname,) if site else (),
            'website_links':[{'url':site,'role':'website'}] if site else [],
            **rules}
