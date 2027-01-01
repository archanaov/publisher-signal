"""Regression for platform attribution and stale contact verification."""
import unittest,os,tempfile
from unittest.mock import patch
from test_scout_outreach import brief,CARD
from scout_outreach import audience

class PlatformSafety(unittest.TestCase):
    def test_ios_bundle_does_not_qualify_android_signal(self):
        r=brief()
        r["identity"].update(source="https://apps.apple.com/us/app/train/id123456789",bundle_id=CARD["bundle"])
        r["appgoblin"]["source"]="https://appgoblin.info/apps/123456789"
        self.assertFalse(audience(r,CARD)["exact"])
        for key in ("123456789","ios:"+CARD["bundle"]):
            self.assertTrue(audience(r,{**CARD,"bundle":key})["qualified"])
    def test_negative_ad_support_and_positive_revenue_are_not_ad_proof(self):
        r=brief()
        r["identity"]["ads_disclosed"]=False
        summary=r["appgoblin"]["summaries"]["summary"]
        summary["ad_supported"]=False
        summary["metrics"]["Estimated monthly ad revenue (USD)"]=900
        q=audience(r,CARD)
        self.assertFalse(q["qualified"]);self.assertIn("contradictory",q["status"])
        r["identity"]["ads_disclosed"]=True
        self.assertTrue(audience(r,CARD)["qualified"])
    def test_contact_edits_invalidate_verified_recipient(self):
        from streamlit.testing.v1 import AppTest
        code='''import streamlit as st
from gtm_scout_tab import render_research
render_research(st,{"company":"Example Transit","bundle":"com.example.train"},"fixture")
'''
        with tempfile.TemporaryDirectory() as temp,patch.dict(os.environ,{"PUBLISHER_SIGNAL_DB":temp+"/bookmarks.sqlite"}),patch("signal_engine.Desk.research",return_value=brief()) as research:
            at=AppTest.from_string(code).run(timeout=30)
            at.button(key="scout_research_fixture").click().run(timeout=30)
            at.text_input(key="scout_poc_name_fixture").set_value("Jane Smith").run(timeout=30)
            at.text_input(key="scout_poc_email_fixture").set_value("jane@example.org").run(timeout=30)
            at.checkbox(key="scout_poc_verified_fixture").check().run(timeout=30)
            self.assertTrue(any(w.label=="Email draft (review and copy)" and "Hi Jane" in w.value for w in at.text_area))
            at.text_input(key="scout_poc_email_fixture").set_value("other@example.org").run(timeout=30)
            self.assertFalse(at.checkbox(key="scout_poc_verified_fixture").value)
            self.assertTrue(any(w.label=="Email draft (review and copy)" and "Hi Team" in w.value for w in at.text_area))
            self.assertFalse(any("other@example.org" in w.value for w in at.text_area))
            at.checkbox(key="scout_poc_verified_fixture").check().run(timeout=30)
            at.text_input(key="scout_poc_name_fixture").set_value("John Doe").run(timeout=30)
            self.assertFalse(at.checkbox(key="scout_poc_verified_fixture").value)
            self.assertTrue(any(w.label=="Email draft (review and copy)" and "Hi Team" in w.value for w in at.text_area))
            self.assertFalse(at.exception)
            self.assertEqual(research.call_count,1)
if __name__=="__main__":unittest.main()
