"""Offline replay of a public historical case read January 1, 2027.
No live provider calls; paraphrased evidence preserves product/format scope.
"""
import os,unittest
from unittest.mock import patch
from public_google import GooglePublic
from signal_engine import Desk
from pitch import ranked_suggest,specific_case_hook,strategic_case_hooks,case_hook
from case_actions import primary_offerwall_case

PKG='com.radio.pocketfm'
APP='Pocket FM: Audio Dramas'
URL='https://www.digitalturbine.com/case-studies/pocket-fm'
STORE='https://play.google.com/store/apps/details?id='+PKG
TITLE='Pocket FM Boosts Incremental Revenue by 15% with DT Offer Wall in Rewarded Ads Stack'
BODY=('Pocket FM operates an audio series platform. To diversify monetization and preserve the listening experience, Pocket FM considered additional revenue for non-paying users. '
      'Pocket FM introduced DT Offer Wall to 20% of Android users alongside the existing offerwall, in a controlled A/B test. '
      'The dual offerwall rollout reported 15% incremental revenue and peak offerwall eCPM of $1.27K in the US. The existing rewarded ads stack provided users a choice of mechanics. '
      'This case documents the offerwall ad unit on Android, not a rewarded video trial.')
IDENT=dict(app=APP,publisher='PocketFM',store_id=PKG,source=STORE,ads_disclosed=True,iap_disclosed=True,category='Entertainment',website_links=[{'url':'https://pocketfm.com','role':'website'}],product_features={'episodic_audio':True})
CASE=dict(source=URL,title=TITLE,scope=APP,exact_app=True,partner_case=True,monetization=True,acquisition=False,context_only=False,read_mode='page text',date='',_text=BODY)
ANGLE='Historical offerwall diversification'

def research():
    def row(u,t,b):return dict(url=u,title=t,full_content=b,excerpts=[b])
    class G(GooglePublic):
        def listing(self,ident):return dict(IDENT)
        def cases(self,ident):return []
    class Client:
        def search(self,*a,**kw):return {'results':[row(URL,TITLE,BODY)]}
        def fetch(self,*a,**kw):return {'results':[row(STORE,APP+' - Google Play','PocketFM\nContains ads\nIn-app purchases\nApp listing.')]}
        def fetch_articles(self,urls,objective):return {'results':[row(URL,TITLE,BODY) for u in urls if u==URL]}
    with patch('public_partner.HUBS',[]),patch('signal_engine.signals',return_value=None):
        return Desk(lambda:Client(),google_factory=lambda:G(fetch=lambda u:b'')).research(PKG,deep=True,economical=True)

class OfferwallGuard(unittest.TestCase):
    def assert_value(self,r):
        self.assertEqual(r['angle'],ANGLE,r)
        self.assertIn('not a standard rewarded video',r['why'])
        self.assertIn('separate',r['linkedin_opener'])
        self.assertIn('Confirm current non-offerwall inventory',r['decision']['validation'])
        self.assertNotIn('15%',r['linkedin_opener'])
        self.assertNotIn('$1.27',r['linkedin_opener'])
        self.assertNotIn('those rewarded',r['linkedin_opener'])
    def test_ranked_actual_case(self):
        self.assert_value(ranked_suggest(IDENT,[CASE]))
        self.assertIsNone(specific_case_hook(CASE,APP))
        self.assertIsNone(case_hook(CASE))
        self.assertEqual([x[0] for x in strategic_case_hooks(CASE,APP,IDENT)],[ANGLE])
    def test_collector(self):
        r=research()
        self.assert_value(r['recommendation'])
    def test_no_future_or_glancing_mention(self):
        self.assertFalse(primary_offerwall_case(dict(CASE,_text=BODY.replace('introduced','plans to introduce'))))
        self.assertFalse(primary_offerwall_case(dict(CASE,title='Earlier ad revenue results')))
        self.assertFalse(primary_offerwall_case(dict(CASE,exact_app=False)))
        self.assertFalse(primary_offerwall_case(dict(CASE,context_only=True)))
        self.assertFalse(primary_offerwall_case(dict(CASE,read_mode='search preview')))
        self.assertEqual(strategic_case_hooks(dict(CASE,_text=BODY.replace('introduced','plans to introduce')),APP,IDENT),[])
        self.assertIsNone(case_hook(dict(CASE,exact_app=False)))
    def test_reviewed_library_routes(self):
        from source_catalog import CATALOG
        from publisher_context import PARTNER_HOSTS,host_matches
        urls={r[2] for r in CATALOG}
        self.assertIn('https://www.liftoff.ai/resources/?type=casestudy',urls)
        self.assertIn('https://advertising.inmobi.com/case-study',urls)
        self.assertTrue(host_matches('www.liftoff.ai',PARTNER_HOSTS))
        self.assertFalse(host_matches('liftoff.ai.example.com',PARTNER_HOSTS))
    def test_actual_streamlit(self):
        from streamlit.testing.v1 import AppTest
        from qa_budget import PublicBudget
        r=research()
        with patch.dict(os.environ,{'PUBLISHER_SIGNAL_PUBLIC_QA':'1'}),patch('signal_engine.Desk.research',return_value=r),patch('qa_budget.PUBLIC_BUDGET',PublicBudget(gap=0)):
            at=AppTest.from_file('streamlit_app.py').run(timeout=30)
            next(w for w in at.text_input if w.label.startswith('Android package')).set_value(PKG)
            next(w for w in at.button if w.label=='Research').click().run(timeout=30)
            self.assertFalse(at.exception)
            opener=next(w for w in at.text_area if w.label=='LinkedIn opener (draft only)').value
            self.assertIn('separate',opener)
            self.assertNotIn('15%',opener)
