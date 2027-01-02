"""Anonymous evidence and mixed-channel attribution, offline replay."""
import os, unittest
from unittest.mock import patch
from case_actions import anonymous_or_cross_channel_case
from signal_engine import Desk
from qa_budget import PublicBudget

APP="Example Weather: Forecasts"
OWNER="Example Forecast Pty Ltd"
PKG="com.example.forecast"
STORE="https://play.google.com/store/apps/details?id="+PKG
IDENT=dict(app=APP,publisher=OWNER,store_id=PKG,source=STORE,ads_disclosed=True,iap_disclosed=True,category="Weather")
URL="https://pubmatic.com/resources/case-study-example-weather.pdf"
TITLE="Case Study – Example Weather"
ANON="A popular Australian weather utility app wanted to diversify demand. The weather app implemented a lightweight SDK and integrated more bidding partners. Overall programmatic revenue increased 33%, and wrapper revenue grew 108%. The app did not name its publisher."
NAMED=ANON.replace("A popular Australian weather utility app", "Example Weather, operated by Example Forecast Pty Ltd,").replace("The app did not name its publisher.","The publisher verified the historical integration.")
MIXED="Example Forecast Pty Ltd publishes Example Weather across web, mobile web, and mobile apps. The publisher consolidated all digital properties under one wrapper. Across all programmatic channels the overall CPM increased 30%; the team simplified reporting."
def row(body,**over):
    return dict(source=URL,title=TITLE,_text=body,read_mode="page text",partner_case=True)|over

def replay(body):
    import test_round31_controlled_nonpayer as fx
    with patch.object(fx,"APP",APP),patch.object(fx,"OWNER",OWNER),patch.object(fx,"IDENT",IDENT),patch.object(fx,"PKG",PKG),patch.object(fx,"STORE",STORE),patch.object(fx,"URL",URL),patch.object(fx,"TITLE",TITLE),patch.object(fx,"BODY",body):
        return fx.research()

class ScopeGuard(unittest.TestCase):
    def test_anonymous_filename(self):
        self.assertEqual(anonymous_or_cross_channel_case(row(ANON),IDENT),"anonymous")
        self.assertEqual(anonymous_or_cross_channel_case(row("Example Weather.pdf\n"+ANON),IDENT),"anonymous")
        self.assertIsNone(anonymous_or_cross_channel_case(row(NAMED),IDENT))
        self.assertIsNone(anonymous_or_cross_channel_case(row(ANON,partner_case=False),IDENT))
    def test_cross_channel(self):
        self.assertEqual(anonymous_or_cross_channel_case(row(MIXED),IDENT),"cross_channel")
        self.assertIsNone(anonymous_or_cross_channel_case(row(MIXED+" Example Weather: Forecasts tested Android in-app banners and increased ad revenue 4%."),IDENT))
        self.assertIsNone(anonymous_or_cross_channel_case(row(MIXED.replace("web, mobile web, and mobile apps","Android apps")),IDENT))
    def test_replay_and_ui(self):
        for body,kind in ((ANON,"Anonymous partner case; target publisher not documented"),(MIXED,"Historical cross-channel wrapper consolidation; app outcome unverified")):
            result=replay(body)
            self.assertTrue(any(e.get("kind")==kind and e.get("context_only") and e.get("read_mode")=="page text" for e in result["evidence"]))
            self.assertFalse(any(e.get("exact_app") and e.get("monetization") for e in result["evidence"]))
            self.assertNotIn("33%",result["recommendation"]["linkedin_opener"])
            self.assertNotIn("30%",result["recommendation"]["linkedin_opener"])
        self.assertTrue(any(e.get("exact_app") for e in replay(NAMED)["evidence"]))
        from streamlit.testing.v1 import AppTest
        with patch.dict(os.environ,{"PUBLISHER_SIGNAL_PUBLIC_QA":"1"}),patch.object(Desk,"research",return_value=replay(ANON)),patch("qa_budget.PUBLIC_BUDGET",PublicBudget(gap=0)):
            at=AppTest.from_file("streamlit_app.py").run(timeout=30)
            next(w for w in at.text_input if w.label.startswith("Android package")).set_value(PKG)
            next(w for w in at.button if w.label=="Research").click().run(timeout=30)
            self.assertFalse(at.exception)
            opener=next(w for w in at.text_area if w.label=="LinkedIn opener (draft only)").value
            self.assertNotIn("33%",opener)
            self.assertNotIn("I read",opener)
