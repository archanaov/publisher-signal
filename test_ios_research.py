import unittest
from unittest.mock import patch
from urllib.error import URLError
from signal_engine import Desk, normalize, EXTENDED_RESEARCH_CALLS, EXTENDED_ARTICLE_LIMIT
from appgoblin import signals
from apple_lookup import identity

APP='1507837365'
URL='https://apps.apple.com/us/app/example/id'+APP
REC={'wrapperType':'software','trackId':int(APP),'trackName':'Wordtrail Adventures','sellerName':'Trail Games LLC',
     'bundleId':'games.trail.wordtrail','trackViewUrl':URL,'sellerUrl':'https://trailgames.org',
     'description':'Daily puzzles and subscriptions. Watch an ad to get hints.', 'fileSizeBytes':'10000000',
     'releaseNotes':'New levels added and improved performance.'}
REPORT={'source':'https://appgoblin.info/apps/'+APP,'status':'ok','summaries':{'summary':{'app_name':'Wordtrail Adventures','ad_supported':True,'metrics':{'Estimated monthly active users':30000,'Estimated monthly ad revenue (USD)':500,'Estimated monthly IAP revenue (USD)':700}}}}
class Client:
    rate_limited=False
    def __init__(self):self.queries=[]
    def search(self,objective,queries):
        self.queries+=queries
        return {'results':[]}
    def fetch(self,url,objective):
        return {'results':[{'url':URL,'title':'Wordtrail Adventures - App Store','excerpts':['Developer\nTrail Games LLC\nIn-App Purchases']}]}
    def fetch_articles(self,urls,objective):return {'results':[]}

class IOS(unittest.TestCase):
    def test_ids(self):
        for inp in (APP,'id'+APP,URL,'https://itunes.apple.com/us/app/id'+APP):self.assertEqual(normalize(inp),APP)
        self.assertEqual(normalize('ios:games.trail.wordtrail'),'ios:games.trail.wordtrail')
        with self.assertRaises(ValueError):normalize('1.25E+09')
    @patch('signal_engine.signals',return_value=REPORT)
    @patch('signal_engine.apple_lookup',return_value=REC)
    def test_ios_end_to_end(self,lookup,ag):
        c=Client();o=Desk(lambda:c).research('ios:games.trail.wordtrail',deep=True)
        lookup.assert_called_once_with('games.trail.wordtrail','US');ag.assert_called_once_with(APP)
        self.assertEqual(o['identity']['store_id'],APP)
        self.assertEqual(o['identity']['publisher'],'Trail Games LLC')
        self.assertTrue(o['identity']['iap_disclosed']);self.assertTrue(o['pitch'])
        self.assertEqual(o['identity']['listing_size'],'10.0 MB')
        self.assertTrue(any('site:apps.apple.com' in q for q in c.queries))
        self.assertTrue(any('site:trailgames.org' in q for q in c.queries))
        self.assertLessEqual(o['searches'],EXTENDED_RESEARCH_CALLS)
    @patch('signal_engine.signals',return_value=REPORT)
    @patch('signal_engine.apple_lookup',return_value=REC)
    def test_apple_and_ag_survive_search_failure(self,lookup,ag):
        class Block(Client):
            def search(self,*a):self.rate_limited=True;raise RuntimeError('429')
        o=Desk(Block).research(APP,deep=True)
        self.assertEqual(o['identity']['store_id'],APP);self.assertTrue(o['pitch'])
        self.assertIn('Rate limited',o['coverage']['Search availability'])
    @patch('signal_engine.signals',return_value=REPORT)
    @patch('signal_engine.apple_lookup',side_effect=URLError('offline'))
    def test_store_fallback(self,lookup,ag):
        o=Desk(Client).research(APP)
        self.assertEqual(o['identity']['store_id'],APP);self.assertTrue(o['pitch'])
    def test_numeric_ag_identity(self):
        def retrieve(ident,suffix,token):return {'store_id':int(ident)} if suffix=='' else {}
        self.assertEqual(signals(APP,'a'*40,True,retrieve)['status'],'ok')
    @patch('signal_engine.signals',return_value=REPORT)
    @patch('signal_engine.apple_lookup',return_value=REC)
    def test_later_lane_recovers_unread_case_even_after_prior_hit(self,lookup,ag):
        first='https://network.org/case-studies/wordtrail';second='https://partner.org/case-studies/wordtrail'
        text='Trail Games LLC and Wordtrail Adventures improved in-app ad revenue and fill rates through a controlled mediation and demand test. Additional bidders increased fill and improved eCPM.'
        def row(u):return dict(url=u,title='Wordtrail Adventures monetization case study',excerpts=[text])
        class Mixed(Client):
            def search(self,objective,queries):
                if 'individual public articles' in objective:return {'results':[row(first)]}
                if 'Independent partner libraries' in objective:return {'results':[row(second)]}
                return {'results':[]}
            def fetch_articles(self,urls,objective):return {'results':[row(u) for u in urls if u in (first,second)]}
        out=Desk(Mixed).research(APP,deep=True)
        self.assertEqual({r['source'] for r in out['evidence'] if not r.get('context_only')},{first,second})
        self.assertLessEqual(out['article_check']['attempted'],EXTENDED_ARTICLE_LIMIT)

    @patch('signal_engine.signals',return_value=None)
    @patch('signal_engine.apple_lookup',return_value=dict(REC,primaryGenreName="Games",description="A puzzle game with subscriptions and in-app purchases."))
    def test_positive_historical_ad_design_is_not_live_ads(self,lookup,ag):
        source="https://trailgames.org/news/opt-in-design"
        body="Trail Games LLC explained Wordtrail Adventures' earlier ad monetisation design. We implemented rewarded videos only. Players appreciate the opt-in design and freedom to choose. Revenue and active mediation were not disclosed."
        def row():return {"url":source,"title":"Introducing ad monetisation with player choice","excerpts":[body],"publish_date":"2026-05-01"}
        class Design(Client):
            def search(self,objective,queries):
                if "first-party ad monetization announcement" in objective:return {"results":[row()]}
                return {"results":[]}
            def fetch_articles(self,urls,objective):
                return {"results":[row()]} if source in urls else {"results":[]}
        o=Desk(Design).research(APP,deep=True)
        self.assertEqual(o["recommendation"]["angle"],"Historical opt-in rewarded ad design")
        self.assertEqual(o["recommendation"]["source"],source)
        self.assertEqual(o["recommendation"]["level"],"qualification")
        self.assertIn("If that format is still",o["recommendation"]["linkedin_opener"])
