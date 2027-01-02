"""A still-valid publisher signal cannot justify outreach to a transferred selected app."""
import os,tempfile,unittest
from hashlib import pbkdf2_hmac
from unittest.mock import patch
import gtm_scout_core as core
import gtm_scout_feed as feed
import gtm_scout_tab as tab
import scout_shared as shared
from test_scout_registered_choices import PUB,DOMAIN,hired,report,seller
from test_scout_appads import registered
from test_scout_shared import Fixture

class SelectedScope(unittest.TestCase):
    def exercise(self,signal,changed):
        from streamlit.testing.v1 import AppTest
        c=core.db(":memory:");feed.init(c);self.addCleanup(c.close)
        _,one=registered(c,1,DOMAIN,PUB)
        _,two=registered(c,2,DOMAIN,PUB)
        feed.append_cards(c,[signal]);c.commit()
        fixture=Fixture();fixture.state["scout_state"].update(shared.snapshot(c))
        rpc=shared.RPC("https://abcdefghijklmnopqrst.supabase.co","fixture-key",fixture.transport)
        salt=b"0"*16;token=salt.hex()+":"+pbkdf2_hmac("sha256",b"fixture",salt,600000).hex()
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{"PUBLISHER_SIGNAL_DB":tmp+"/book.sqlite"}),patch("scout_shared.configuration",return_value=rpc),patch("scout_shared.run",return_value={"status":"completed","result":{}}),patch("scout_auto.free_ready",return_value=False),patch.object(core.Net,"raw",side_effect=AssertionError("No network")),patch("signal_engine.Desk.research",side_effect=lambda target,**kw:report(target)) as call:
            at=AppTest.from_file("streamlit_app.py");at.secrets["PUBLISHER_SIGNAL_ACCESS"]=token
            at.run(timeout=30);at.sidebar.text_input[0].set_value("fixture");at.sidebar.button[0].click().run(timeout=30)
            k=tab.lead_id(signal)
            at.button(key="scout_research_"+k).click().run(timeout=30)
            at.selectbox(key="scout_registered_choice_"+k).select(one).run(timeout=30)
            at.button(key="scout_research_go_"+k).click().run(timeout=30)
            self.assertFalse(at.exception)
            self.assertEqual(call.call_count,1)
            self.assertTrue(any(w.label=="Email draft (review and copy)" for w in at.text_area))
            fixture.state["scout_state"]["apps"][one].update(changed)
            at.button(key="scout_run_today").click().run(timeout=30)
            self.assertFalse(at.exception)
            self.assertEqual(call.call_count,1)
            self.assertFalse(any(w.label=="Email draft (review and copy)" for w in at.text_area))
            self.assertTrue(any("no outreach draft" in w.value for w in at.info))
            # The sibling remains legitimately eligible. Select manually
            # even if the current unique-app inference hides the picker.
            at.text_input(key="scout_research_target_"+k).set_value(two).run(timeout=30)
            at.button(key="scout_research_go_"+k).click().run(timeout=30)
            self.assertFalse(at.exception)
            self.assertEqual(call.call_count,2)
            self.assertTrue(any(w.label=="Email draft (review and copy)" for w in at.text_area))
        self.assertFalse(fixture.budget)
    def test_hiring_app_owner_transfer(self):
        self.exercise(hired(),{"company":"Independent New Owner"})
    def test_supply_app_domain_transfer(self):
        self.exercise(dict(seller(),seller_source="https://ssp.example/sellers.json",scope="Domain only"),{"domain":"new.example.org"})
