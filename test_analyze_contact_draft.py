import unittest,os,time
from unittest.mock import patch
from analyze_outreach import format_drafts,first_name
from qa_budget import PublicBudget

class AnalyzeDraftTests(unittest.TestCase):
    def fixture(self):
        return {'identity':{'app':'Fixture Game','publisher':'Fixture Studio','source':'https://play.google.com/store/apps/details?id=fixture.game','ads_disclosed':True},'errors':[],'evidence':[],'searches':0,'elapsed_sec':0,'input':'fixture.game','recommendation':{'angle':'Protect paid conversions','why':'A historical case; verify today.','source':'https://example.org/case','score':75,'linkedin_opener':'Could optional hint ads earn more without changing the reward?','level':'test'},'pitch':'Could additional demand help the existing optional hint ads earn more without changing the reward? Open to a quick call?','efficient_early_exit':True}
    def test_private_name_is_only_greeting_and_pitch_stays_intact(self):
        b=self.fixture();d=format_drafts(b,'Émilie Dubois');self.assertEqual(d['subject'],'Ad monetization for Fixture Game');self.assertIn('Hi Émilie,',d['email']);self.assertIn(b['pitch'],d['email']);self.assertEqual(d['email'].count('Open to a quick call?'),1);self.assertTrue(d['linkedin'].startswith('Hi Émilie,'));self.assertNotIn('Émilie',str(b))
    def test_hold_and_qualification_not_mislabeled(self):
        b=self.fixture();b['recommendation']['hold_outreach']=True;self.assertIsNone(format_drafts(b,'Team'));b['recommendation'].update(hold_outreach=False,level='qualification');d=format_drafts(b);self.assertFalse(d['qualified_hypothesis']);self.assertEqual(d['subject'],'Advertising setup at Fixture Game')
    def test_name_rejects_pasted_sensitive_contact_record(self):
        for n in ('joe@example.org','Joe joe@example.org','Joe\n12345','https://example.org','<Joe>'):self.assertEqual(first_name(n),'')
    def test_context_is_not_repeated_in_fallback_short(self):
        b=self.fixture();b['pitch']='A verified context sentence.\n\n'+b['pitch'];b['contact_context_source']='https://example.org/public';b['recommendation'].pop('linkedin_opener');self.assertEqual(format_drafts(b)['linkedin'].count('A verified context sentence.'),1)
    def test_ui_public_has_subject_body_but_no_private_name_field(self):
        from streamlit.testing.v1 import AppTest
        with patch.dict(os.environ,{'PUBLISHER_SIGNAL_PUBLIC_QA':'1'}),patch('signal_engine.Desk.research',return_value=self.fixture()) as research,patch('qa_budget.PUBLIC_BUDGET',PublicBudget(gap=0)):
            at=AppTest.from_file('streamlit_app.py').run(timeout=30)
            self.assertFalse(any('Verified contact name' in x.label for x in at.text_input))
            next(x for x in at.text_input if x.label.startswith('Android package')).set_value('fixture.game')
            next(x for x in at.button if x.label=='Research').click().run(timeout=30)
            self.assertFalse(at.exception);self.assertEqual(next(x for x in at.text_area if x.label=='Email subject').value,'Ad monetization for Fixture Game');self.assertIn('Hi Team,',next(x for x in at.text_area if x.label=='Detailed draft').value);self.assertNotIn('contact_name',research.call_args.kwargs)
    def test_private_contact_name_not_used_for_research_or_cached_brief(self):
        import tempfile
        from pathlib import Path
        from hashlib import pbkdf2_hmac
        from streamlit.testing.v1 import AppTest
        salt=b"0"*16;digest=pbkdf2_hmac("sha256",b"fixture",salt,600000).hex()
        with tempfile.TemporaryDirectory() as path,patch.dict(os.environ,{'PUBLISHER_SIGNAL_PUBLIC_QA':'1','PUBLISHER_SIGNAL_DB':str(Path(path)/'private.sqlite'),'GEO_CHECKPOINT_DB':str(Path(path)/'geo.sqlite'),'GTM_SCOUT_DB':str(Path(path)/'scout.sqlite')}),patch('signal_engine.Desk.research',return_value=self.fixture()) as research,patch('gtm_scout_tab.render_gtm_scout'),patch('geo_batch.render_geo_tab'):
            at=AppTest.from_file('streamlit_app.py');at.secrets['PUBLISHER_SIGNAL_ACCESS']=salt.hex()+':'+digest;at.session_state['_signal_verified']=digest;at.session_state['_signal_expires']=time.time()+300;at.run(timeout=30)
            self.assertFalse(at.exception)
            next(x for x in at.text_input if x.label.startswith('Android package')).set_value('fixture.game')
            next(x for x in at.text_input if x.label.startswith('Verified contact name')).set_value('Émilie Dubois')
            next(x for x in at.button if x.label=='Research').click().run(timeout=30)
            self.assertFalse(at.exception);self.assertIn('Hi Émilie,',next(x for x in at.text_area if x.label=='Detailed draft').value)
            self.assertNotIn('Émilie',str(research.call_args));self.assertNotIn('Émilie',str(at.session_state['completed_briefs']));self.assertNotIn('Émilie',str(at.session_state['brief']))
            at.session_state['_signal_expires']=time.time()-10;at.run(timeout=30)
            self.assertFalse(at.exception);self.assertFalse(any('Verified contact name' in x.label for x in at.text_input));self.assertFalse(any('Émilie' in x.value for x in at.text_area))
if __name__=='__main__':unittest.main()
