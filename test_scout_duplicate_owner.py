"""Verified app ownership prevents a completed alias resurfacing as a fresh prospect."""
import os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from hashlib import pbkdf2_hmac
import gtm_scout_tab as tab
import gtm_scout_feed as feed
import gtm_scout_core as core
from test_scout_auto import card,app_brief
from scout_outreach import audience

class DuplicateOwner(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/"scout.sqlite"
        self.old=card(1,company="Portfolio Brand")
        self.new=card(2,company="Example Holdings LLC")
        self.other=card(3,company="Other Developer LLC")
        # This test isolates shared-domain owner dedup, not stale-domain evidence.
        self.other.update(source="https://multi.example/app-ads.txt",programmatic_evidence="https://multi.example/app-ads.txt")
        with tab.private_db(self.path) as c:
            feed.put(c,"apps",{self.old["bundle"]:{"company":"Example Holdings Ltd","domain":"multi.example"},
                               self.new["bundle"]:{"company":"Example Holdings LLC","domain":"multi.example"},
                               self.other["bundle"]:{"company":"Other Developer LLC","domain":"multi.example"}})
            feed.append_cards(c,[self.old,self.new,self.other])
            tab.set_completed(c,self.old,True)
    def test_alias_and_sibling_hold_but_not_shared_domain(self):
        with tab.private_db(self.path) as c:
            self.assertTrue(tab.is_completed(c,self.new))
            self.assertTrue(tab.is_completed(c,dict(company="Example Holdings",bundle="")))
            self.assertFalse(tab.is_completed(c,self.other))
            tab.set_completed(c,self.old,False)
            self.assertFalse(tab.is_completed(c,self.new))
    def test_company_signal_matches_only_normalized_exact_owner(self):
        brief=app_brief(self.new)
        self.assertTrue(audience(brief,dict(company="Example Holdings Ltd"))["qualified"])
        self.assertFalse(audience(brief,dict(company="Example Holdings Group"))["qualified"])
    def test_authenticated_dashboard_excludes_completed_alias_sibling(self):
        from streamlit.testing.v1 import AppTest
        from test_scout_shared import Fixture
        import scout_shared as shared
        fixture=Fixture()
        with tab.private_db(self.path) as c:
            for key in ("cards","apps","completed_leads"):
                fixture.state["scout_state"][key]=feed.get(c,key,[])
        rpc=shared.RPC("https://abcdefghijklmnopqrst.supabase.co","fixture-key",fixture.transport)
        salt=b"0"*16;token=salt.hex()+":"+pbkdf2_hmac("sha256",b"fixture",salt,600000).hex()
        with patch.dict(os.environ,{"GTM_SCOUT_DB":str(self.path),"PUBLISHER_SIGNAL_DB":self.temp.name+"/bookmarks.sqlite"}),patch("scout_shared.configuration",return_value=rpc),patch.object(core.Net,"raw",side_effect=AssertionError("No network")):
            at=AppTest.from_file("streamlit_app.py")
            at.secrets["PUBLISHER_SIGNAL_ACCESS"]=token
            at.run(timeout=30);at.sidebar.text_input[0].set_value("fixture");at.sidebar.button[0].click().run(timeout=30)
            self.assertFalse(at.exception)
            keys={w.key for w in at.button}
            self.assertNotIn("scout_research_"+tab.lead_id(self.new),keys)
            self.assertIn("scout_research_"+tab.lead_id(self.other),keys)
            self.assertTrue(any("updates for previously contacted publishers" in x.label for x in at.expander))
            self.assertFalse(fixture.budget)
if __name__=="__main__":unittest.main()
