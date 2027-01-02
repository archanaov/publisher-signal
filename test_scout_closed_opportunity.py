"""A withdrawn source must not leave an old ready outreach draft."""
import time, unittest, tempfile, os
from unittest.mock import patch
from hashlib import pbkdf2_hmac
from contextlib import nullcontext
from datetime import datetime,timezone
import gtm_scout_core as core
import gtm_scout_feed as feed
import gtm_scout_tab as tab
import scout_auto as auto
import scout_shared as shared
from test_scout_shared import Fixture
from test_scout_auto import card,app_brief

class ClosedOpportunity(unittest.TestCase):
    def setUp(self):
        self.now=time.time()
        self.c=core.db(":memory:");feed.init(self.c);self.addCleanup(self.c.close)
        self.app=card(1,"Observed chart rise")
        self.app["observed"]=feed.stamp(self.now-90)
        self.job=feed.make_card("New relevant opening (first seen)","Careers",self.app["company"],
            "https://fixture1.example/careers/adops",feed.stamp(self.now-60),
            event="job-1",ownership_source="https://fixture1.example/careers",
            role="Advertising Monetization Manager")
        self.assertTrue(feed.actionable(self.job))
        self.prepared=auto.outcome(app_brief(self.app),self.app)
        self.assertEqual(self.prepared["status"],"ready")
        self.prepared.update(publisher=tab.publisher_key(self.app["company"]),bundle=self.app["bundle"],at=self.now-30)
        self.closed=dict(self.job,closed_observed=feed.stamp(self.now-5))
    def match(self,key,source=None):
        return auto.matching({key:self.prepared},source or self.app,tab.publisher_key,
            resolved_bundle=self.app["bundle"],now=self.now,related_signals=[self.closed])
    def test_closed_original_holds_but_unrelated_job_does_not(self):
        result=self.match(tab.lead_id(self.job))
        self.assertEqual(result["status"],"hold")
        self.assertIn("now closed",result["qualification"])
        self.assertNotIn("body",result)
        self.assertEqual(self.match(tab.lead_id(self.app)),self.prepared)
    def test_manual_selection_remembers_company_level_source_after_resolving_app(self):
        result=self.match("manual",dict(self.job,bundle=self.app["bundle"]))
        self.assertEqual(result["status"],"hold")
        self.assertIn("now closed",result["qualification"])
    def test_source_retired_during_research_is_never_stored_ready(self):
        x=card(2)
        feed.append_cards(self.c,[x])
        def research(ident):
            feed.put(self.c,"cards",[dict(x,authorization_superseded_at=feed.stamp(time.time()))])
            return app_brief(x)
        with patch.dict(os.environ,{"SCOUT_AUTO_LIMIT":"2"}):
            result=auto.execute(self.c,lambda:nullcontext(),research=research,ready=lambda:True)
        self.assertEqual(result["finished"],1)
        row=next(iter(auto.summary(self.c)["records"].values()))
        self.assertEqual(row["status"],"hold")
        self.assertNotIn("body",row)
        self.assertEqual(auto.summary(self.c)["attempts"],1)
    def test_closed_original_hidden_on_authenticated_scout_dashboard(self):
        from streamlit.testing.v1 import AppTest
        fixture=Fixture()
        fixture.state["scout_state"]["cards"]=[self.app,self.closed]
        fixture.state["scout_state"]["aux_attempts"]={auto.STATE:{"version":1,"blocked_until":0,"records":{tab.lead_id(self.job):self.prepared}}}
        rpc=shared.RPC("https://abcdefghijklmnopqrst.supabase.co","fixture-key",fixture.transport)
        salt=b"0"*16;token=salt.hex()+":"+pbkdf2_hmac("sha256",b"fixture",salt,600000).hex()
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{"PUBLISHER_SIGNAL_DB":tmp+"/book.sqlite"}),patch("scout_shared.configuration",return_value=rpc),patch("scout_auto.default_research",side_effect=AssertionError("No auto research")):
            at=AppTest.from_file("streamlit_app.py")
            at.secrets["PUBLISHER_SIGNAL_ACCESS"]=token
            at.run(timeout=30);at.sidebar.text_input[0].set_value("fixture");at.sidebar.button[0].click().run(timeout=30)
            self.assertFalse(at.exception)
            self.assertTrue(any("0 qualified, draft-ready" in a.value for a in at.caption))
            self.assertTrue(any("now closed" in a.value for a in at.markdown))
            self.assertFalse(any(a.label=="Email draft" for a in at.text_area))
            self.assertFalse(fixture.budget)
