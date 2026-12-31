import unittest
from signal_engine import select_article_urls,partner_queries
from pitch import ranked_suggest,product_ad_guard

class RetrievalPriorityTests(unittest.TestCase):
    def test_first_party_monetization_preview_gets_read_not_promoted(self):
        official={'source':'https://studio.org/news/monetization','title':'Introducing ad monetisation','kind':'Publisher monetization lead','context_only':True,'exact_app':True,'monetization':True,'first_party':True}
        rivals=[{'source':f'https://partner{i}.org/research','title':'Case study','monetization':True,'partner_case':True,'exact_app':True} for i in range(3)]
        self.assertEqual(select_article_urls(rivals+[official],[])[0],official['source'])
        self.assertTrue(any('"Studio Example"' in q and 'site:unity.com' in q for q in partner_queries('Merge example: Puzzle','Studio Example Ltd.')))
    def test_merge_game_guard_and_liveops_validation_do_not_imply_competitive_match(self):
        identity={'app':'Merge Example','publisher':'Studio Example','source':'https://play.google.com/store/apps/details?id=example.merge','ads_disclosed':True,'iap_disclosed':True,'product_features':{'merge_puzzles':True,'competitive_matches':True}}
        self.assertEqual(product_ad_guard(identity),'without interrupting puzzle progression')
        case={'source':'https://studio.org/liveops','title':'Merge Example case','scope':'Merge Example','exact_app':True,'liveops_signal':True,'read_mode':'article extract'}
        rec=ranked_suggest(identity,[case],{'status':'disabled','source':'https://appgoblin.info/apps/example.merge'})
        self.assertEqual(rec['angle'],'Segmented LiveOps: monetize non-payers');self.assertIn('purchase conversion',rec['decision']['validation']);self.assertNotIn('competitive matches',rec['decision']['validation']);self.assertNotIn('https://appgoblin.info/apps/example.merge',rec['sources'])
    def test_policy_candidate_is_read_before_hold_in_full_collector(self):
        from unittest.mock import patch
        from signal_engine import Desk
        pkg='org.clearmessenger';store='https://play.google.com/store/apps/details?id='+pkg;site='https://clearmessenger.org/';faq='https://help.clearmessenger.org/cost';app='ClearMessenger Private Messenger';owner='ClearMessenger Foundation'
        listing=f'[{owner}](https://play.google.com/store/apps/dev?id=1234)\n[Website]({site})\nAbout this app\nPrivate conversations and secure calls.'
        policy='ClearMessenger offers no ads or tracking in ClearMessenger. The app is maintained by an independent nonprofit, funded by grants and donations. It is free to use around the world.'
        def row(url,title,body):return {'url':url,'title':title,'full_content':body,'excerpts':[body]}
        class Collector:
            def __init__(self):self.reads=[];self.queries=[]
            def fetch(self,*a,**k):return {'results':[row(store,app+' - Google Play',listing)]}
            def search(self,objective,queries):
                self.queries.extend(queries)
                if any('no ads' in q for q in queries):return {'results':[row(faq,'Cost to use ClearMessenger',policy)]}
                return {'results':[]}
            def fetch_articles(self,urls,objective):
                self.reads.extend(urls)
                return {'results':[row(u,'Cost to use ClearMessenger',policy) if u==faq else row(u,'ClearMessenger',('Private messaging. '+('Secure communication. '*6))) for u in urls]}
        c=Collector()
        with patch('signal_engine.signals',return_value=None):r=Desk(lambda:c).research(pkg,deep=True)
        self.assertIn(faq,c.reads);self.assertTrue(r['recommendation'].get('hold_outreach'),str(r));self.assertEqual(r['recommendation']['hold_reason'],'publisher_policy_no_ads');self.assertFalse(r['pitch'])
if __name__=='__main__':unittest.main()
