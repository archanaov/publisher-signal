import unittest,os
from unittest.mock import patch
from qa_budget import PublicBudget

class PartialResearchUI(unittest.TestCase):
    def test_rate_limit_discloses_wait_and_incomplete_coverage(self):
        from streamlit.testing.v1 import AppTest
        data={'identity':None,'errors':['Search provider returned HTTP 429; results may be partial.'],'evidence':[],'searches':0,'elapsed_sec':0,'input':'fixture.app','search_blocked_status':429,'retry_after':'14401','coverage':{'Search availability':'Rate limited; results may be partial'}}
        with patch.dict(os.environ,{'PUBLISHER_SIGNAL_PUBLIC_QA':'1'}),patch('signal_engine.Desk.research',return_value=data) as call,patch('qa_budget.PUBLIC_BUDGET',PublicBudget(gap=0)):
            at=AppTest.from_file('streamlit_app.py').run(timeout=30)
            next(x for x in at.text_input if x.label.startswith('Android package')).set_value('fixture.app')
            next(x for x in at.button if x.label=='Research').click().run(timeout=30)
            self.assertFalse(at.exception);self.assertTrue(any('at least 241 minutes' in x.value and 'missing case study' in x.value for x in at.warning));self.assertFalse(at.text_area);call.assert_called_once()
    def test_direct_verified_article_is_not_described_as_no_article(self):
        from streamlit.testing.v1 import AppTest
        data={'identity':None,'errors':[],'evidence':[{'title':'Historical case','source':'https://example.org/case','kind':'Historical case','scope':'Fixture','date':'2025-01-01','read_mode':'page text','context_only':False}],'searches':0,'elapsed_sec':0,'input':'fixture.app','article_check':{'attempted':0},'appgoblin':{'source':'https://appgoblin.info/apps/fixture.app','status':'disabled','calls':0}}
        with patch.dict(os.environ,{'PUBLISHER_SIGNAL_PUBLIC_QA':'1'}),patch('signal_engine.Desk.research',return_value=data),patch('qa_budget.PUBLIC_BUDGET',PublicBudget(gap=0)):
            at=AppTest.from_file('streamlit_app.py').run(timeout=30)
            next(x for x in at.text_input if x.label.startswith('Android package')).set_value('fixture.app')
            next(x for x in at.button if x.label=='Research').click().run(timeout=30)
            self.assertFalse(at.exception);self.assertTrue(any('Verified direct public evidence' in x.value for x in at.caption));self.assertTrue(any('disabled in public QA' in x.value for x in at.caption))
if __name__=='__main__':unittest.main()
