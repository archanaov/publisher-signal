import unittest,os
from unittest.mock import patch
from case_actions import app_channel_scope
from pitch import ranked_suggest
from signal_engine import Desk
from public_google import GooglePublic
ID="com.qcplay.snail.android.na"
APP="Super Snail"
BASE="https://play.google.com/store/apps/details?id="+ID
I=dict(app=APP,publisher="Qcplay",store_id=ID,source=BASE,ads_disclosed=True,iap_disclosed=True)
CASE=dict(source="https://unity.com/resources/qcplay",title="Qcplay increases ad ARPDAU with Unity Ads bidder",_text="Qcplay tested Unity Ads bidder and traditional instances for Super Snail. The A/B test lifted ad ARPDAU 71% and waterfall revenue 65%. Super Snail leveraged the Unity Ads bidder on all iOS traffic. After rollout ad ARPDAU increased by 29%. We look forward to expanding the use of the bidder to Android traffic.",exact_app=True,partner_case=True,monetization=True,acquisition=False,read_mode="page text",date="2023-10-18",scope=APP)
class PlatformPhase(unittest.TestCase):
    def test_scope(self):
        self.assertEqual(app_channel_scope(CASE,I),"other_platform_complete_target_planned")
        self.assertEqual(app_channel_scope(CASE,dict(I,source="https://apps.apple.com/us/app/super-snail/id123")),"")
        self.assertEqual(app_channel_scope(dict(CASE,_text=CASE["_text"]+" Later Super Snail implemented the bidder on Android."),I),"")
        d=ranked_suggest(I,[CASE])
        self.assertNotIn("71%",d["linkedin_opener"])
        self.assertNotIn("29%",d["linkedin_opener"])
        self.assertNotIn("bidder",d["linkedin_opener"].lower())
    def test_collector_ui(self):
        class G(GooglePublic):
            def listing(self,ident):return dict(I)
            def cases(self,identity):return []
        def row(c):return dict(url=c["source"],title=c["title"],full_content=c["_text"],excerpts=[c["_text"]])
        class Client:
            def search(self,*args,**kwargs):return {"results":[row(CASE)]}
            def fetch(self,*args,**kwargs):return {"results":[row(dict(source=BASE,title=APP+" - Google Play",_text="Super Snail\nContains ads\nIn-app purchases"))]}
            def fetch_articles(self,urls,objective):return {"results":[row(CASE)] if CASE["source"] in urls else []}
        with patch("public_partner.HUBS",[]),patch("signal_engine.signals",return_value=None):
            r=Desk(lambda:Client(),google_factory=lambda:G(fetch=lambda u:b"")).research(ID,deep=True,economical=True)
        e=next(e for e in r["evidence"] if e["source"]==CASE["source"])
        self.assertTrue(e["context_only"],e)
        self.assertIn("target-platform",e["kind"])
        from streamlit.testing.v1 import AppTest
        from qa_budget import PublicBudget
        with patch.dict(os.environ,{"PUBLISHER_SIGNAL_PUBLIC_QA":"1"}),patch("signal_engine.Desk.research",return_value=r),patch("qa_budget.PUBLIC_BUDGET",PublicBudget(gap=0)):
            at=AppTest.from_file("streamlit_app.py").run(timeout=30)
            next(w for w in at.text_input if w.label.startswith("Android package")).set_value(ID)
            next(w for w in at.button if w.label=="Research").click().run(timeout=30)
            self.assertFalse(at.exception)
            opener=next(w for w in at.text_area if w.label=="LinkedIn opener (draft only)").value
            self.assertNotIn("71%",opener);self.assertNotIn("29%",opener);self.assertNotIn("bidder",opener.lower())
