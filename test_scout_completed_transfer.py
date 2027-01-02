"""Completing an app never transfers that relationship to an acquiring publisher."""
import os,tempfile,unittest
from unittest.mock import patch
from hashlib import pbkdf2_hmac
import gtm_scout_tab as tab
import gtm_scout_feed as feed
import gtm_scout_core as core
import scout_shared as shared
from test_scout_shared import Fixture
from test_scout_auto import card,app_brief

class CompletedTransfer(unittest.TestCase):
    def setUp(self):
        self.c=core.db(":memory:");feed.init(self.c);self.addCleanup(self.c.close)
        self.old=card(1,company="Old Brand")
        self.seller=card(2,company="Old Holdings LLC")
        self.buyer=card(3,company="New Studio LLC")
        self.old['source']="https://fixture1.example/app-ads.txt"
        feed.put(self.c,"apps",{
            self.old["bundle"]:{"company":"Old Holdings Ltd","domain":"fixture1.example"},
            self.seller["bundle"]:{"company":"Old Holdings LLC","domain":"fixture2.example"},
            self.buyer["bundle"]:{"company":"New Studio LLC","domain":"fixture3.example"}})
        feed.append_cards(self.c,[self.old,self.seller,self.buyer])
        tab.set_completed(self.c,self.old,True)
        apps=feed.apps(self.c)
        apps[self.old["bundle"]]["company"]="New Studio LLC"
        feed.put(self.c,"apps",apps)

    def test_completed_scope_keeps_sell_side_and_exact_app_not_acquirer(self):
        self.assertTrue(tab.completed_scope(self.c,self.seller))
        self.assertTrue(tab.completed_scope(self.c,dict(company="New Studio LLC",bundle=self.old["bundle"])))
        self.assertFalse(tab.completed_scope(self.c,self.buyer))
        tab.validate_state("completed_leads", feed.get(self.c,"completed_leads",{}))

    def test_authenticated_run_today_researches_acquirers_unrelated_app_only(self):
        from streamlit.testing.v1 import AppTest
        fixture=Fixture()
        for key in ("cards","apps","completed_leads"):
            fixture.state["scout_state"][key]=feed.get(self.c,key,[])
        rpc=shared.RPC("https://abcdefghijklmnopqrst.supabase.co","fixture-key",fixture.transport)
        salt=b"0"*16;token=salt.hex()+":"+pbkdf2_hmac("sha256",b"fixture",salt,600000).hex()
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{"PUBLISHER_SIGNAL_DB":tmp+"/book.sqlite","SCOUT_AUTO_LIMIT":"2"}),patch("scout_shared.configuration",return_value=rpc),patch("scout_shared.run",return_value={"status":"completed","result":{}}),patch.object(core.Net,"raw",side_effect=AssertionError("No network")),patch("scout_auto.free_ready",return_value=True),patch("scout_auto.default_research",return_value=app_brief(self.buyer,8001)) as research:
            at=AppTest.from_file("streamlit_app.py");at.secrets["PUBLISHER_SIGNAL_ACCESS"]=token
            at.run(timeout=30);at.sidebar.text_input[0].set_value("fixture");at.sidebar.button[0].click().run(timeout=30)
            self.assertFalse(at.exception)
            at.button(key="scout_run_today").click().run(timeout=30)
            self.assertFalse(at.exception)
            self.assertEqual([r.args[0] for r in research.call_args_list],[self.buyer["bundle"]])
            self.assertEqual(sum(w.label=="Email draft" for w in at.text_area),1)
            at.button(key="scout_run_today").click().run(timeout=30)
            self.assertEqual(research.call_count,1)
        self.assertFalse(fixture.budget)

if __name__=="__main__":unittest.main()
