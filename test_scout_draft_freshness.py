import time,unittest
from datetime import datetime,timezone
from scout_auto import matching,MAX_DRAFT_AGE
from gtm_scout_tab import publisher_key

def stamp(t):return datetime.fromtimestamp(t,timezone.utc).isoformat()
class DraftFreshness(unittest.TestCase):
    def setUp(self):
        self.now=time.time()
        self.app="com.fixture.app"
        self.row={"publisher":publisher_key("Fixture LLC"),"bundle":self.app,"at":self.now-10,
                  "status":"ready","body":"private draft","mau":9000}
        self.card={"company":"Fixture LLC","bundle":self.app,"observed":stamp(self.now-20)}
    def check(self,card=None,**kw):
        return matching({"key":self.row},card or self.card,publisher_key,now=self.now,**kw)
    def test_recent_exact_draft_remains_ready(self):
        self.assertEqual(self.check(),self.row)
    def test_future_signal_requires_manual_refresh_without_old_draft(self):
        result=self.check(dict(self.card,observed=stamp(self.now)))
        self.assertEqual(result["status"],"hold")
        self.assertIn("new evidence",result["qualification"])
        self.assertNotIn("body",result);self.assertNotIn("mau",result)
    def test_stale_draft_not_current_qualification(self):
        self.row["at"]=self.now-MAX_DRAFT_AGE-1
        result=self.check()
        self.assertIn("seven days",result["qualification"])
        self.assertNotIn("body",result)
    def test_ambiguous_company_signal_never_borrows_old_app_draft(self):
        x=dict(self.card,bundle="")
        self.assertEqual(self.check(x)["status"],"hold")
        self.assertEqual(self.check(x,resolved_bundle=self.app),self.row)
        self.assertIsNone(self.check(x,resolved_bundle="com.other.app"))
    def test_malformed_date_fails_closed(self):
        result=self.check(dict(self.card,observed="not a date"))
        self.assertEqual(result["status"],"hold")
        self.assertNotIn("body",result)
    def test_stale_shared_draft_hidden_in_authenticated_dashboard(self):
        import os,tempfile
        from unittest.mock import patch
        from hashlib import pbkdf2_hmac
        from streamlit.testing.v1 import AppTest
        from test_scout_shared import Fixture
        from test_scout_auto import card,app_brief
        import scout_shared as shared
        from scout_auto import STATE,outcome
        from gtm_scout_tab import lead_id
        fixture=Fixture()
        x=card(1)
        fixture.state["scout_state"]["cards"]=[x]
        prepared=outcome(app_brief(x),x)
        self.assertEqual(prepared["status"],"ready")
        prepared.update(publisher=publisher_key(x["company"]),bundle=x["bundle"],at=self.now-MAX_DRAFT_AGE-1)
        fixture.state["scout_state"]["aux_attempts"]={STATE:{"version":1,"blocked_until":0,"records":{lead_id(x):prepared}}}
        rpc=shared.RPC("https://abcdefghijklmnopqrst.supabase.co","fixture-key",fixture.transport)
        salt=b"0"*16
        token=salt.hex()+":"+pbkdf2_hmac("sha256",b"fixture",salt,600000).hex()
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{"PUBLISHER_SIGNAL_DB":tmp+"/book.sqlite"}),patch("scout_shared.configuration",return_value=rpc),patch("scout_auto.default_research",side_effect=AssertionError("Should not auto research")):
            at=AppTest.from_file("streamlit_app.py")
            at.secrets["PUBLISHER_SIGNAL_ACCESS"]=token
            at.run(timeout=30)
            at.sidebar.text_input[0].set_value("fixture")
            at.sidebar.button[0].click().run(timeout=30)
            self.assertFalse(at.exception)
            self.assertTrue(any("0 qualified, draft-ready" in a.value for a in at.caption))
            self.assertFalse(any(a.label=="Email draft" for a in at.text_area))
            self.assertTrue(any("seven days old" in a.value for a in at.markdown))
            self.assertTrue(any("refresh the exact app" in a.value for a in at.info))
