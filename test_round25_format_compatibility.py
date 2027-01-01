"""Replays of two public historical AdMob cases; no live provider calls."""
import unittest,os
from unittest.mock import patch
from signal_engine import Desk,case_matches_app_descriptor
from pitch import documented_paid_inventory
from opportunity_reasoning import documented_format
from test_round14_rewarded_service_economics import CASE, BODY, STORE, OWNER, A, ID
OPEN="https://admob.google.com/home/resources/instabridge-doubles-app-open-revenue-with-admob-mediation/"
SIB="com.instabridge.android.mobiledata"
SNAME="Instabridge: eSIM + Internet"
SSTORE="https://play.google.com/store/apps/details?id="+SIB
# Paraphrased independently verified historic findings, different denominators.
OPEN_BODY="Instabridge is Degoo's flagship app with a Wi-Fi map and eSIM internet plans. Earlier app-open ads ran at loading screens. The team applied eCPM floors and frequency caps to preserve user experience. They added networks into app open mediation waterfalls, doubling app open revenue. AdMob reporting data 2025."
def replay(ident,app,store):
    def row(u,t,b):return dict(url=u,title=t,excerpts=[b],full_content=b)
    articles=[row(CASE,"Instabridge boosts revenue with rewarded interstitial",BODY),row(OPEN,"Instabridge doubles app open revenue with AdMob Mediation",OPEN_BODY)]
    class Client:
        def search(self,objective,queries):
            if "exact official Google Play" in objective:return {"results":[row(store,app+" - Apps on Google Play",f"[{OWNER}](https://play.google.com/store/apps/dev?id=5766113960745724007)\nContains ads\nIn-app purchases\nMobile Internet, WiFi map and eSIM.")]}
            return {"results":articles}
        def fetch_articles(self,urls,objective):return {"results":[x for x in articles if x["url"] in urls]}
    with patch("signal_engine.signals",return_value=None):
        return Desk(lambda:Client()).research(ident,deep=True)
class FormatCompatibility(unittest.TestCase):
    def test_actual_two_app_collector(self):
        self.assertFalse(case_matches_app_descriptor(SNAME,"Instabridge boosts revenue with rewarded interstitial",BODY,SIB))
        r=replay(ID,A,STORE)
        p=r["recommendation"]
        self.assertEqual(p["angle"],"Historical rewarded connectivity access",r["evidence"])
        self.assertIn("rewarded interstitial",p["decision"]["validation"])
        self.assertIn("connectivity costs",p["decision"]["validation"])
        c=[x for x in p["decision"]["competing_strategies"] if x["angle"]=="Historical app-open auction strategy"]
        self.assertTrue(c,p["decision"])
        self.assertIn("denominators",c[0]["reason"])
        self.assertIn("time to first core task or connection",c[0]["reason"])
        self.assertNotIn("10%",p["linkedin_opener"])
        s=replay(SIB,SNAME,SSTORE)
        self.assertFalse(any(e.get("exact_app") and e["source"] in {CASE,OPEN} for e in s["evidence"]),s["evidence"])
        self.assertNotIn(s["recommendation"]["angle"],("Historical rewarded connectivity access","Historical app-open auction strategy"))
    def test_distinct_formats(self):
        self.assertEqual(documented_format({"angle":"Historical rewarded connectivity access","case_exact_app":True},"placement"),"rewarded-interstitial")
        self.assertEqual(documented_format({"angle":"Historical rewarded video strategy","case_exact_app":True},"placement"),"rewarded")
        self.assertEqual(documented_paid_inventory("The team implemented rewarded interstitial ads. Ad revenue grew."),"rewarded interstitial")
    def test_ui(self):
        from streamlit.testing.v1 import AppTest
        from qa_budget import PublicBudget
        r=replay(ID,A,STORE)
        with patch.dict(os.environ,{"PUBLISHER_SIGNAL_PUBLIC_QA":"1"}),patch("signal_engine.Desk.research",return_value=r),patch("qa_budget.PUBLIC_BUDGET",PublicBudget(gap=0)):
            at=AppTest.from_file("streamlit_app.py").run(timeout=30)
            next(w for w in at.text_input if w.label.startswith("Android package")).set_value(ID)
            next(w for w in at.button if w.label=="Research").click().run(timeout=30)
            self.assertFalse(at.exception)
            opener=next(w for w in at.text_area if w.label=="LinkedIn opener (draft only)").value
            self.assertIn("rewarded interstitial",opener)
            self.assertIn("supported",opener)
