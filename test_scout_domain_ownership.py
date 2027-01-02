"""An original owner leaving a domain invalidates existing outreach scope."""
import os,tempfile,time,unittest
from hashlib import pbkdf2_hmac
from unittest.mock import patch
import gtm_scout_core as core
import gtm_scout_feed as feed
import gtm_scout_tab as tab
import scout_auto as auto
import scout_shared as shared
from test_scout_auto import card,app_brief
from test_scout_registration_conflict import register
from test_scout_shared import Fixture

class DomainOwnership(unittest.TestCase):
    def setUp(self):
        self.c=core.db(":memory:");feed.init(self.c);self.addCleanup(self.c.close)
        self.x=card(1);self.x["observed"]=feed.stamp(time.time()-60)
        register(self.c,self.x)
        self.domain=dict(self.x,kind="New publisher-domain authorization",bundle="",app="",store="",scope="Domain only")
        self.news=dict(self.x,kind="Observed chart rise",source="https://news.example/article")
        self.sibling=card(2)
    def test_conflict_blocks_both_scope_and_exact_candidate(self):
        self.assertFalse(feed.registration_conflict(self.c,self.x))
        self.assertFalse(feed.registration_conflict(self.c,self.domain))
        register(self.c,self.x,owner="New Independent Operator")
        for x in (self.x,self.domain):
            self.assertTrue(feed.registration_conflict(self.c,x))
            self.assertEqual(auto.candidate_bundle(self.c,x,tab.publisher_key),"")
        self.assertFalse(auto.registered_choices(self.c,self.domain,tab.publisher_key))
        # The old independent app signal is likewise invalid after an owner
        # change. Unrelated new-owner evidence is a separate decision.
        self.assertTrue(feed.registration_conflict(self.c,self.news))
        self.assertEqual(auto.candidate_bundle(self.c,self.news,tab.publisher_key),"")
    def test_same_normalized_owner_is_not_conflict(self):
        register(self.c,self.sibling,owner=self.x["company"]+" LLC",domain="fixture1.example")
        self.assertFalse(feed.registration_conflict(self.c,self.x))
        self.assertFalse(feed.registration_conflict(self.c,self.domain))
        self.assertEqual(auto.candidate_bundle(self.c,self.domain,tab.publisher_key),"")
    def test_prior_ready_draft_held_on_other_active_card(self):
        row=auto.outcome(app_brief(self.x),self.x)
        self.assertEqual(row["status"],"ready")
        row.update(publisher=tab.publisher_key(self.x["company"]),bundle=self.x["bundle"],at=time.time()-5)
        register(self.c,self.x,domain="new.example")
        register(self.c,self.sibling,domain="fixture1.example")
        for original in (self.x,self.domain):
            self.assertTrue(feed.registration_conflict(self.c,original))
            got=auto.matching({tab.lead_id(original):row},self.news,tab.publisher_key,conflicted_signals=[original])
            self.assertEqual(got["status"],"hold");self.assertNotIn("body",got)
        self.assertEqual(auto.matching({tab.lead_id(self.news):row},self.news,tab.publisher_key,conflicted_signals=[self.x])["status"],"ready")
    def test_authenticated_run_today_no_stale_ready_draft_or_research(self):
        from streamlit.testing.v1 import AppTest
        fixture=Fixture()
        row=auto.outcome(app_brief(self.x),self.x)
        self.assertEqual(row["status"],"ready")
        row.update(publisher=tab.publisher_key(self.x["company"]),bundle=self.x["bundle"],at=time.time()+1)
        register(self.c,self.x,domain="new.example")
        register(self.c,self.sibling,domain="fixture1.example")
        fixture.state["scout_state"].update(cards=[self.x,self.news,self.domain],apps=feed.apps(self.c))
        fixture.state["scout_state"]["aux_attempts"]={auto.STATE:{"version":1,"blocked_until":0,"records":{tab.lead_id(self.x):row}}}
        rpc=shared.RPC("https://abcdefghijklmnopqrst.supabase.co","fixture-key",fixture.transport)
        salt=b"0"*16;token=salt.hex()+":"+pbkdf2_hmac("sha256",b"fixture",salt,600000).hex()
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{"PUBLISHER_SIGNAL_DB":tmp+"/book.sqlite","SCOUT_AUTO_LIMIT":"2"}),patch("scout_shared.configuration",return_value=rpc),patch("scout_shared.run",return_value={"status":"completed","result":{}}),patch("scout_auto.free_ready",return_value=True),patch.object(core.Net,"raw",side_effect=AssertionError("No network")),patch("scout_auto.default_research",side_effect=AssertionError("No repeat")) as research:
            at=AppTest.from_file("streamlit_app.py");at.secrets["PUBLISHER_SIGNAL_ACCESS"]=token
            at.run(timeout=30);at.sidebar.text_input[0].set_value("fixture");at.sidebar.button[0].click().run(timeout=30)
            at.button(key="scout_run_today").click().run(timeout=30)
            self.assertFalse(at.exception);self.assertEqual(research.call_count,0)
            self.assertTrue(any("0 qualified, draft-ready" in x.value for x in at.caption))
            self.assertFalse(any(x.label=="Email draft" for x in at.text_area))
        self.assertFalse(fixture.budget)
