"""Previous contact is a private owner/app exclusion, not deal or completion."""
import os,tempfile,unittest
from unittest.mock import patch
from hashlib import pbkdf2_hmac
import gtm_scout_core as core
import gtm_scout_feed as feed
import gtm_scout_tab as tab
import scout_shared as shared
import scout_auto as auto
from test_scout_auto import card,app_brief
from test_scout_shared import Fixture

class ContactHistoryTests(unittest.TestCase):
    def setUp(self):
        self.f=Fixture();self.rpc=shared.RPC("https://abcdefghijklmnopqrst.supabase.co","fixture-key",self.f.transport)
        self.prior=card(1,company="Fixture Product Brand")
        self.sibling=card(2,company="Fixture Holding Ltd")
        self.other=card(3,company="Different Developer LLC")
        self.apps={self.prior["bundle"]:{"company":"Fixture Holding LLC","domain":"shared.example"},
                   self.sibling["bundle"]:{"company":"Fixture Holding Ltd","domain":"new.example"},
                   self.other["bundle"]:{"company":"Different Developer LLC","domain":"shared.example"}}
        self.f.state["scout_state"].update(apps=self.apps,cards=[self.prior,self.sibling,self.other])
    def test_history_persists_across_owner_alias_and_new_card_but_not_domain(self):
        c=shared.mirror(self.rpc.call("scout_read"))
        with shared.edit(self.rpc,c):
            feed.set_contacted(c,self.prior["company"],self.prior["bundle"])
            with self.assertRaises(ValueError):feed.set_contacted(c,"person@example.org")
        c.close()
        c=shared.mirror(self.rpc.call("scout_read"));self.addCleanup(c.close)
        self.assertTrue(feed.previously_contacted(c,self.sibling["company"],self.sibling["bundle"]))
        self.assertTrue(feed.previously_contacted(c,"Fixture Holding"))
        self.assertFalse(tab.completed_scope(c,self.sibling))
        self.assertFalse(tab.is_completed(c,self.other))
        self.assertFalse(feed.get(c,"suppressed_publishers",[]))
        with shared.edit(self.rpc,c):
            new=dict(self.sibling,event="new-account",source="https://new.example/app-ads.txt")
            feed.append_cards(c,[new])
        with shared.edit(self.rpc,c):
            reservation=auto.reserve(c)
            self.assertEqual(reservation[1]["bundle"],self.other["bundle"])
        with shared.edit(self.rpc,c):feed.set_contacted(c,remove=feed.contacted(c)[0])
        self.assertFalse(feed.previously_contacted(c,self.sibling["company"],self.sibling["bundle"]))
    def test_authenticated_ui_mark_and_new_lead_auto_research(self):
        from streamlit.testing.v1 import AppTest
        salt=b"0"*16;token=salt.hex()+":"+pbkdf2_hmac("sha256",b"fixture",salt,600000).hex()
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{"GTM_SCOUT_DB":tmp+"/scout.sqlite","PUBLISHER_SIGNAL_DB":tmp+"/book.sqlite","SCOUT_AUTO_LIMIT":"2"}),patch("scout_shared.configuration",return_value=self.rpc),patch("scout_shared.run",return_value={"status":"completed","result":{}}),patch.object(core.Net,"raw",side_effect=AssertionError("No network")),patch("scout_auto.free_ready",return_value=True),patch("scout_auto.default_research",side_effect=lambda ident:app_brief(self.other,8001)) as research:
            at=AppTest.from_file("streamlit_app.py");at.secrets["PUBLISHER_SIGNAL_ACCESS"]=token
            at.run(timeout=30);at.sidebar.text_input[0].set_value("fixture");at.sidebar.button[0].click().run(timeout=30)
            self.assertFalse(at.exception)
            at.button(key="scout_contacted_"+tab.lead_id(self.prior)).click().run(timeout=30)
            self.assertFalse(at.exception)
            self.assertEqual(len(self.f.state["scout_state"]["aux_attempts"][feed.CONTACTED_KEY]),1)
            keys={w.key for w in at.button}
            self.assertNotIn("scout_research_"+tab.lead_id(self.sibling),keys)
            self.assertTrue(any(feed.CONTACTED_LABEL in x.value for x in at.caption))
            at.button(key="scout_run_today").click().run(timeout=30)
            self.assertFalse(at.exception)
            self.assertEqual([x.args[0] for x in research.call_args_list],[self.other["bundle"]])
            self.assertEqual(sum(x.label=="Email draft" for x in at.text_area),1)
            self.assertTrue(any("1 qualified, draft-ready" in x.value for x in at.caption))
            at.run(timeout=30);self.assertEqual(research.call_count,1)
        self.assertFalse(self.f.budget)

if __name__=="__main__":unittest.main()
