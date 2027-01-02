"""Current store website verification for all seller authorizations."""
import os,tempfile,unittest
from unittest.mock import patch
from scout_outreach import audience,draft_plan
from scout_auto import outcome
from test_scout_auto import card,app_brief
import gtm_scout_core as core

class ExactAuthorizationScope(unittest.TestCase):
    def test_current_store_website_changed_despite_exact_bundle(self):
        for kind in ("New exact app-domain authorization","New direct app-ads authorization"):
            x=card(1,kind)
            b=app_brief(x,9000)
            self.assertTrue(audience(b,x)["qualified"])
            b["identity"]["website_links"]=[{"role":"website","url":"https://new-developer.example/"}]
            q=audience(b,x)
            self.assertFalse(q["qualified"])
            self.assertIn("authorization domain",q["status"])
            self.assertFalse(draft_plan(b,x,q)["draft_ready"])
            result=outcome(b,x)
            self.assertEqual(result["status"],"hold")
            self.assertNotIn("body",result)
    def test_dev_site_not_privacy_or_parent_domain(self):
        x=card(1)
        b=app_brief(x)
        for links in ([],[{"role":"privacy policy","url":"https://fixture1.example"}],
                      [{"role":"website","url":"https://sub.fixture1.example/"}]):
            b["identity"]["website_links"]=links
            self.assertFalse(audience(b,x)["qualified"])
        b["identity"]["website_links"]=[{"role":"website","url":"https://fixture1.example/app/"}]
        self.assertTrue(audience(b,x)["qualified"])
    def test_missing_or_malformed_authorization_holds(self):
        x=card(1);b=app_brief(x)
        for source in ("","http://fixture1.example/app-ads.txt","https://fixture1.example/sellers.json","https://[malformed/app-ads.txt","https://user:pass@fixture1.example/app-ads.txt","https://fixture1.example/app-ads.txt?x=1"):
            self.assertFalse(audience(b,dict(x,source=source))["qualified"])
        self.assertTrue(audience(b,x)["qualified"])
    def test_ui_research_rechecks_exact_authorization_scope(self):
        from streamlit.testing.v1 import AppTest
        x=card(1)
        b=app_brief(x)
        b["identity"]["website_links"]=[{"role":"website","url":"https://new-developer.example/"}]
        code="""import streamlit as st
from gtm_scout_tab import render_research
render_research(st, %r, "fixture")
""" % x
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{"PUBLISHER_SIGNAL_DB":tmp+"/book.sqlite"}),patch.object(core.Net,"raw",side_effect=AssertionError("No network")),patch("signal_engine.Desk.research",return_value=b) as research:
            at=AppTest.from_string(code).run(timeout=30)
            at.button(key="scout_research_fixture").click().run(timeout=30)
            self.assertFalse(at.exception)
            self.assertEqual(research.call_count,1)
            self.assertTrue(any("authorization domain" in m.value for m in at.markdown))
            self.assertFalse(any(w.label=="Email draft (review and copy)" for w in at.text_area))
