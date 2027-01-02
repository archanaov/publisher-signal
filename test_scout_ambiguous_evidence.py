"""Unknown or stale sibling evidence must not assign a company event to the only ad-known app."""
import unittest,time,tempfile,os
from unittest.mock import patch
from hashlib import pbkdf2_hmac
import gtm_scout_core as core
import gtm_scout_feed as feed
import gtm_scout_tab as tab
import scout_auto as auto
import scout_shared as shared
from test_scout_shared import Fixture
from test_scout_registered_choices import hired,seller,PUB,DOMAIN
from test_scout_appads import registered

class AmbiguousEvidence(unittest.TestCase):
    def setUp(self):
        self.c=core.db(":memory:");feed.init(self.c);self.addCleanup(self.c.close)
        _,self.one=registered(self.c,1,DOMAIN,PUB)
        _,self.two=registered(self.c,2,"other.example.org",PUB)
    def evidence(self,when):
        rows=feed.apps(self.c);rows[self.two]["ad_evidence_at"]=when
        if not when:rows[self.two]["ad_evidence"]=""
        feed.put(self.c,"apps",rows);self.c.commit()
    def test_missing_and_stale_sibling_not_an_automatic_choice(self):
        for when in ("",feed.stamp(time.time()-40*feed.DAY)):
            self.evidence(when)
            self.assertEqual(set(auto.registered_choices(self.c,hired(),tab.publisher_key)),{self.one,self.two})
            self.assertFalse(auto.candidate_bundle(self.c,hired(),tab.publisher_key))
            self.assertEqual(auto.candidate_bundle(self.c,seller(),tab.publisher_key),self.one)
        # Exact title signals remain exact; domain-limited sibling can't
        # make a different domain's single known app ambiguous.
        x=dict(hired(),bundle=self.one)
        self.assertEqual(auto.candidate_bundle(self.c,x,tab.publisher_key),self.one)
        # Domain signal is also held if another registered app shares it.
        _,self.three=registered(self.c,3,DOMAIN,PUB)
        rows=feed.apps(self.c);rows[self.three].update(ad_evidence="",ad_evidence_at="");feed.put(self.c,"apps",rows)
        self.assertFalse(auto.candidate_bundle(self.c,seller(),tab.publisher_key))
    def test_authenticated_run_does_not_spend_on_arbitrary_app(self):
        from streamlit.testing.v1 import AppTest
        self.evidence("");x=hired();feed.append_cards(self.c,[x]);self.c.commit()
        fixture=Fixture();fixture.state["scout_state"].update(shared.snapshot(self.c))
        rpc=shared.RPC("https://abcdefghijklmnopqrst.supabase.co","fixture-key",fixture.transport)
        salt=b"0"*16;token=salt.hex()+":"+pbkdf2_hmac("sha256",b"fixture",salt,600000).hex()
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{"PUBLISHER_SIGNAL_DB":tmp+"/book.sqlite","SCOUT_AUTO_LIMIT":"2"}),patch("scout_shared.configuration",return_value=rpc),patch("scout_shared.run",return_value={"status":"completed","result":{}}),patch("scout_auto.free_ready",return_value=True),patch.object(core.Net,"raw",side_effect=AssertionError("No network")),patch("scout_auto.default_research",side_effect=AssertionError("Ambiguous company signal")) as research:
            at=AppTest.from_file("streamlit_app.py");at.secrets["PUBLISHER_SIGNAL_ACCESS"]=token
            at.run(timeout=30);at.sidebar.text_input[0].set_value("fixture");at.sidebar.button[0].click().run(timeout=30)
            at.button(key="scout_run_today").click().run(timeout=30)
            self.assertFalse(at.exception);self.assertEqual(research.call_count,0)
            k=tab.lead_id(x)
            at.button(key="scout_research_"+k).click().run(timeout=30)
            self.assertFalse(at.exception);self.assertEqual(research.call_count,0)
            self.assertTrue(any(w.key=="scout_registered_choice_"+k for w in at.selectbox))
        self.assertFalse(fixture.budget)
