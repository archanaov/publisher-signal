import os,unittest
from unittest.mock import patch
from qa_budget import PublicBudget

class DecisionUI(unittest.TestCase):
    def test_public_entrypoint_shows_action_measurement_and_competitor(self):
        from streamlit.testing.v1 import AppTest
        src='https://example.org/case'
        rec={'angle':'Review eligible free-tier inventory','why':'Exact historical evidence; confirm present setup.', 'source':src,'score':90,'linkedin_opener':'A grounded opener.', 'decision':{'evidence_strength':'Read exact-app historical evidence','current_problem':'Protect paid conversions','test_action':'Test an existing free-tier placement','validation':'Compare net revenue and paid conversion','competing_strategies':[{'angle':'Increase frequency','evidence':'Evidence-informed hypothesis','reason':'Less relevant and riskier','source':src}]}}
        brief={'identity':{'app':'Fixture app','publisher':'Fixture publisher','source':'https://play.google.com/store/apps/details?id=fixture.app','ads_disclosed':True},'errors':[],'evidence':[],'searches':0,'elapsed_sec':0,'input':'fixture.app','recommendation':rec,'pitch':'A longer grounded draft.'}
        with patch.dict(os.environ,{'PUBLISHER_SIGNAL_PUBLIC_QA':'1'}),patch('signal_engine.Desk.research',return_value=brief),patch('qa_budget.PUBLIC_BUDGET',PublicBudget(gap=0)):
            at=AppTest.from_file('streamlit_app.py');at.run(timeout=30)
            next(x for x in at.text_input if x.label.startswith('Android package ID')).set_value('fixture.app')
            next(x for x in at.button if x.label=='Research').click().run(timeout=30)
            self.assertFalse(at.exception)
            values=[x.value for x in at.markdown]
            self.assertTrue(any('What to test' in x and 'existing free-tier placement' in x for x in values))
            self.assertTrue(any('How to measure it' in x and 'paid conversion' in x for x in values))
            self.assertTrue(any('Why this opportunity first?'==x.label for x in at.expander))
            self.assertEqual(next(x for x in at.text_area if x.label=='LinkedIn opener (draft only)').value,'A grounded opener.')
            self.assertTrue(any('Less relevant and riskier' in x.value for x in at.caption))
if __name__=='__main__':unittest.main()
