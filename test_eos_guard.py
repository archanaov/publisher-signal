import unittest
from datetime import date,timedelta
from unittest.mock import patch
from website_research import lifecycle_notice,navigation
from signal_engine import Desk,article_key,u_is_index
from pitch import ranked_suggest
from scout_outreach import draft_plan
from test_website_research import Client,result,STORE,STORE_TEXT,SITE
NOTICE=SITE+'/notice'
NAME='Wordtrail Adventures'
DATE=(date.today()+timedelta(days=90)).isoformat()
TITLE=NAME+' End of Service FAQ'
BODY=(f'We are announcing the end of service for {NAME}. The end of service date is {DATE}. '+ 'We thank our users for supporting the community. '*4)
IDENTITY={'app':NAME,'publisher':'Trail Games','source':STORE,'ads_disclosed':True,'website_links':[{'url':SITE,'role':'website'}]}
def row(**kwargs):
    return dict({'url':NOTICE,'title':TITLE,'_text':BODY,'read_mode':'article extract'},**kwargs)
class LifecycleTests(unittest.TestCase):
    def test_verified_current_notice_blocks_draft_even_if_paid_model(self):
        notice=lifecycle_notice(row(),IDENTITY,True)
        self.assertEqual(notice['lifecycle_end'],DATE)
        rec=ranked_suggest(IDENTITY,[notice,{'scope':NAME,'source':'https://vendor.org/case','exact_app':True,'monetization':True,'read_mode':'article extract','_text':f'{NAME} added bidding to increase eCPM.'}])
        self.assertTrue(rec['hold_outreach']);self.assertEqual(rec['opener'],'')
        plan=draft_plan({'identity':IDENTITY,'recommendation':rec,'evidence':[notice]},{},{'qualified':True,'status':'qualified'})
        self.assertFalse(plan['draft_ready'])
    def test_preview_and_untrusted_are_not_proof(self):
        self.assertTrue(lifecycle_notice(row(),IDENTITY,False)['context_only'])
        self.assertIsNone(lifecycle_notice(row(url='https://vendor.org/notice'),IDENTITY,True))
        self.assertIsNone(lifecycle_notice(row(read_mode='search preview'),IDENTITY,True))
    def test_sdk_or_feature_no_hold(self):
        self.assertIsNone(lifecycle_notice(row(title=NAME+' SDK End of Service FAQ'),IDENTITY,True))
        self.assertIsNone(lifecycle_notice(row(_text=f'{NAME}. Our offerwall end of service date is {DATE}.'),IDENTITY,True))
    def test_wrong_app_undated_cancelled_no_hold(self):
        self.assertIsNone(lifecycle_notice(row(title='Other app End of Service FAQ'),IDENTITY,True))
        self.assertIsNone(lifecycle_notice(row(_text=f'{NAME}: end of service date unknown.'),IDENTITY,True))
        self.assertIsNone(lifecycle_notice(row(_text=f'{NAME}: end of service date {DATE} cancelled.'),IDENTITY,True))
    def test_exact_subject_date_label(self):
        i=dict(IDENTITY, app="Example Reader – Comics and Novels", website_links=[{"url":"https://example.org","role":"website"}])
        r=row(url="https://example.org/news/12",title="Example Reader End of Service FAQ",_text=f"Example Reader closure dates. * End of Example Reader service: {DATE}")
        self.assertEqual(lifecycle_notice(r,i,True)['lifecycle_end'], DATE)
    def test_aggregator_index_not_real_case(self):
        self.assertTrue(u_is_index("https://directory.example/company/example-adnetwork","Example Adnetwork B2B Case Studies & Customer Successes"))
        self.assertFalse(u_is_index("https://directory.example/company/example-reader","Example Reader financial report"))
    def test_other_app_scope_never_holds(self):
        self.assertIsNone(lifecycle_notice(row(_text=f'{NAME}. Other service will end on {DATE}.'),IDENTITY,True))
        self.assertIsNone(lifecycle_notice(row(title=NAME+' 2 End of Service FAQ'),IDENTITY,True))
        self.assertIsNone(lifecycle_notice(row(title='Other app End of Service FAQ: '+NAME),IDENTITY,True))
    @patch('signal_engine.signals',return_value=None)
    def test_store_navigation_and_rank(self,_):
        class Closing(Client):
            def fetch_articles(self,urls,objective):
                return {'results':[result(u,TITLE if u==NOTICE else NAME,BODY if u==NOTICE else NAME+' current product. [End of service FAQ]('+NOTICE+') '+('App info '*15)) for u in urls]}
        brief=Desk(lambda:Closing()).research('trail.word',deep=True)
        self.assertTrue(brief['recommendation']['hold_outreach'],brief)
        self.assertFalse(brief['pitch'])
if __name__=='__main__':unittest.main()
