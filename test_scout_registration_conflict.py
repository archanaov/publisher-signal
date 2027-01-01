"""An updated exact store registration must block old ownership/domain drafts."""
import os,time,tempfile,unittest
from hashlib import pbkdf2_hmac
from unittest.mock import patch
import gtm_scout_core as core
import gtm_scout_feed as feed
import gtm_scout_tab as tab
import scout_auto as auto
import scout_shared as shared
from test_scout_shared import Fixture
from test_scout_auto import card,app_brief

def register(c,x,owner=None,domain=None):
    feed.add_app(c,{"app":x["app"],"publisher":owner or x["company"],"source":x["store"],
                    "ads_disclosed":True,"website_links":[{"role":"website","url":"https://"+(domain or "fixture1.example")}]},x["bundle"])

class RegistrationConflict(unittest.TestCase):
    def setUp(self):
        self.c=core.db(":memory:");feed.init(self.c);self.addCleanup(self.c.close)
        self.x=card(1)
        register(self.c,self.x)
        feed.append_cards(self.c,[self.x])
    def test_changed_owner_skips_stale_candidate_and_uses_other_lead(self):
        self.assertFalse(feed.registration_conflict(self.c,self.x))
        register(self.c,self.x,owner="New Independent Operator")
        self.assertIn("publisher differs",feed.registration_conflict(self.c,self.x))
        other=card(2)
        feed.append_cards(self.c,[other])
        with patch.dict(os.environ,{"SCOUT_AUTO_LIMIT":"2"}):
            res=auto.reserve(self.c)
        self.assertEqual(res[1]["bundle"],other["bundle"])
        self.assertEqual(auto.summary(self.c)["attempts"],1)
    def test_changed_domain_invalidates_authorization_not_independent_news(self):
        register(self.c,self.x,domain="new.example")
        self.assertIn("website differs",feed.registration_conflict(self.c,self.x))
        news=dict(self.x,kind="Verified app discovery",source="https://news.example/article")
        self.assertFalse(feed.registration_conflict(self.c,news))
        self.assertEqual(auto.candidate_bundle(self.c,news,tab.publisher_key),self.x["bundle"])
    def test_normalized_owner_is_not_conflict(self):
        register(self.c,self.x,owner=self.x["company"]+" LLC")
        self.assertFalse(feed.registration_conflict(self.c,self.x))
    def test_owner_change_during_research_suppresses_ready_result(self):
        from contextlib import nullcontext
        def research(ident):
            register(self.c,self.x,owner="New Operator")
            return app_brief(self.x)
        with patch.dict(os.environ,{"SCOUT_AUTO_LIMIT":"2"}):
            r=auto.execute(self.c,lambda:nullcontext(),research=research,ready=lambda:True)
        self.assertEqual(r["finished"],1)
        row=next(iter(auto.summary(self.c)["records"].values()))
        self.assertEqual(row["status"],"hold");self.assertNotIn("body",row)

    def test_authenticated_ui_hides_stale_ready_draft_after_registration_change(self):
        from streamlit.testing.v1 import AppTest
        fixture=Fixture()
        x=self.x
        prepared=auto.outcome(app_brief(x),x)
        self.assertEqual(prepared["status"],"ready")
        prepared.update(publisher=tab.publisher_key(x["company"]),bundle=x["bundle"],at=time.time()-5)
        register(self.c,x,owner="New Operator")
        fixture.state["scout_state"]["cards"]=[x]
        fixture.state["scout_state"]["apps"]=feed.apps(self.c)
        fixture.state["scout_state"]["aux_attempts"]={auto.STATE:{"version":1,"blocked_until":0,"records":{tab.lead_id(x):prepared}}}
        rpc=shared.RPC("https://abcdefghijklmnopqrst.supabase.co","fixture-key",fixture.transport)
        salt=b"0"*16;token=salt.hex()+":"+pbkdf2_hmac("sha256",b"fixture",salt,600000).hex()
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{"PUBLISHER_SIGNAL_DB":tmp+"/book.sqlite"}),patch("scout_shared.configuration",return_value=rpc),patch("scout_auto.default_research",side_effect=AssertionError("No auto research")):
            at=AppTest.from_file("streamlit_app.py");at.secrets["PUBLISHER_SIGNAL_ACCESS"]=token
            at.run(timeout=30);at.sidebar.text_input[0].set_value("fixture");at.sidebar.button[0].click().run(timeout=30)
            self.assertFalse(at.exception)
            self.assertTrue(any("0 qualified, draft-ready" in a.value for a in at.caption))
            self.assertTrue(any("publisher differs" in a.value for a in at.info))
            self.assertFalse(any(a.label=="Email draft" for a in at.text_area))
            self.assertFalse(any(a.key=="scout_research_"+tab.lead_id(x) for a in at.button))
            self.assertFalse(fixture.budget)

if __name__=="__main__":unittest.main()
