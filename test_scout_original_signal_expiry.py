"""A surviving sibling signal cannot renew a draft from a missing or expired event."""
import os,time,tempfile,unittest
from hashlib import pbkdf2_hmac
from unittest.mock import patch
import gtm_scout_core as core
import gtm_scout_feed as feed
import gtm_scout_tab as tab
import scout_auto as auto
import scout_shared as shared
from test_scout_auto import card,app_brief
from test_scout_shared import Fixture

class OriginalSignalExpiry(unittest.TestCase):
    def setUp(self):
        self.now=time.time()
        self.original=card(1)
        self.original["observed"]=feed.stamp(self.now-31*auto.DAY)
        self.original["publication_date"]=self.original["observed"][:10]
        self.other=dict(self.original,kind="Observed chart rise",source="https://store.example/chart",observed=feed.stamp(self.now-300),publication_date=feed.stamp(self.now-300)[:10])
        self.row=auto.outcome(app_brief(self.original),self.original)
        self.assertEqual(self.row["status"],"ready")
        self.row.update(publisher=tab.publisher_key(self.original["company"]),bundle=self.original["bundle"],at=self.now-60)
        self.key=tab.lead_id(self.original)
    def test_expired_original_does_not_borrow_recent_other_signal(self):
        for signals in ([self.original,self.other],[self.other]):
            with self.subTest(signals=signals):
                x=auto.matching({self.key:self.row},self.other,tab.publisher_key,now=self.now,authoritative_signals=signals)
                self.assertEqual(x["status"],"hold")
                self.assertNotIn("body",x)
        active=dict(self.original,observed=feed.stamp(self.now-350),publication_date=feed.stamp(self.now-350)[:10])
        x=auto.matching({self.key:self.row},self.other,tab.publisher_key,now=self.now,authoritative_signals=[active,self.other])
        self.assertEqual(x["status"],"ready")
    def test_authenticated_run_today_holds_expired_and_preserves_attempt(self):
        from streamlit.testing.v1 import AppTest
        fixture=Fixture()
        fixture.state["scout_state"]["cards"]=[self.original,self.other]
        fixture.state["scout_state"]["aux_attempts"]={auto.STATE:{"version":1,"blocked_until":0,"records":{self.key:self.row}}}
        rpc=shared.RPC("https://abcdefghijklmnopqrst.supabase.co","fixture-key",fixture.transport)
        salt=b"0"*16;token=salt.hex()+":"+pbkdf2_hmac("sha256",b"fixture",salt,600000).hex()
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{"PUBLISHER_SIGNAL_DB":tmp+"/book.sqlite","SCOUT_AUTO_LIMIT":"2"}),patch("scout_shared.configuration",return_value=rpc),patch("scout_shared.run",return_value={"status":"completed","result":{}}),patch("scout_auto.free_ready",return_value=True),patch.object(core.Net,"raw",side_effect=AssertionError("No network")),patch("scout_auto.default_research",side_effect=AssertionError("No repeat")) as research:
            at=AppTest.from_file("streamlit_app.py");at.secrets["PUBLISHER_SIGNAL_ACCESS"]=token
            at.run(timeout=30);at.sidebar.text_input[0].set_value("fixture");at.sidebar.button[0].click().run(timeout=30)
            at.button(key="scout_run_today").click().run(timeout=30)
            self.assertFalse(at.exception);self.assertEqual(research.call_count,0)
            self.assertTrue(any("0 qualified, draft-ready" in a.value for a in at.caption))
            self.assertTrue(any("original research signal is no longer current" in a.value for a in at.markdown))
            self.assertFalse(any(a.label=="Email draft" for a in at.text_area))
        self.assertFalse(fixture.budget)
