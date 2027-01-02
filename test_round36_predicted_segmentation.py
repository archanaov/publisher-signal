"""Offline replay of public case facts, with paraphrased evidence."""
import unittest,os
from unittest.mock import patch
from case_actions import controlled_predicted_segmentation,action_candidates
from pitch import ranked_suggest
from signal_engine import Desk
from public_google import GooglePublic

PKG="com.redemptiongames.sugar"
APP="Sweet Escapes"
URL="https://admob.google.com/home/resources/admob-smart-segmentation-doubles-ad-revenue/"
STORE="https://play.google.com/store/apps/details?id="+PKG
TITLE="Redemption Games uses mediation with smart segmentation to grow app revenue"
BODY=("Redemption Games launched [Sweet Escapes]("+STORE+") in 2019. "
      "Their original network did not fill all inventory. The publisher integrated AdMob mediation without testing the migration. "
      "Smart segmentation separated predicted purchasers from predicted non-purchasers for rewarded ads. "
      "Redemption compared mediation alone against mediation with smart segmentation. "
      "They randomly assigned users. They kept the same placements and design. "
      "The control group represented 20% of users. They monitored conversion and retention for 30 days. "
      "CPMs increased by 40% and ARPU grew by 43%. Total app revenue doubled with audience growth.")
I=dict(app=APP,publisher="Redemption Games",store_id=PKG,source=STORE,ads_disclosed=True,iap_disclosed=True,category="Puzzle",description="Match-3 puzzles and bakery decoration.")
CASE=dict(source=URL,title=TITLE,_text=BODY,exact_app=True,monetization=True,partner_case=True,read_mode="page text",outcome_only_scope=True)
ANGLE="Historical controlled predicted-purchaser segmentation"
class PredictedSegmentation(unittest.TestCase):
    def test_eligibility_scope(self):
        self.assertTrue(controlled_predicted_segmentation(BODY,APP))
        self.assertFalse(controlled_predicted_segmentation(BODY,"Sweet Escapes 2"))
        self.assertFalse(controlled_predicted_segmentation(BODY+" See [Different Title](https://play.google.com/store/apps/details?id=com.other.game).",APP))
        for original,replacement in [
            ("predicted purchasers from predicted non-purchasers","purchasers from non-purchasers"),
            ("compared mediation","planned to compare mediation"),
            ("randomly assigned","self-selected"),
            ("The control group","The rewarded group"),
            ("kept the same placements","changed placements"),
            ("same placements and design","same placements but changed design"),
            ("audience growth","more ads"),
            ("launched [Sweet Escapes]","launched [Sweet Escapes 2]"),
            ("Redemption compared","For another game Redemption compared"),
        ]:
            self.assertFalse(controlled_predicted_segmentation(BODY.replace(original,replacement),APP),original)
    def test_ranking_safe(self):
        self.assertIn(ANGLE,[x[0] for x in action_candidates(CASE,APP)])
        self.assertNotIn(ANGLE,[x[0] for x in action_candidates(dict(CASE,exact_app=False),APP)])
        self.assertNotIn(ANGLE,[x[0] for x in action_candidates(dict(CASE,read_mode="search preview"),APP)])
        r=ranked_suggest(I,[CASE])
        self.assertEqual(r["angle"],ANGLE,r)
        v=r["decision"]["validation"]
        self.assertIn("not confirmed non-payers",v)
        self.assertIn("audience growth",v)
        self.assertIn("before opt-in",v)
        self.assertNotIn("40%",r["linkedin_opener"])
        self.assertNotIn("43%",r["linkedin_opener"])
        self.assertNotIn("AdMob",r["linkedin_opener"])
    def test_research_and_ui(self):
        class G(GooglePublic):
            def listing(self,ident):return dict(I)
            def cases(self,ident):return []
        def row(u,t,b):return dict(url=u,title=t,full_content=b,excerpts=[b])
        class Client:
            def search(self,*a,**kw):return {"results":[dict(url=URL,title=TITLE,excerpts=["Redemption Games launched Sweet Escapes in 2019 and wanted to improve fill while protecting IAP."])]}
            def fetch(self,*a,**kw):return {"results":[row(STORE,APP+" - Google Play","Redemption Games\nContains ads\nIn-app purchases\nMatch-3 puzzles.")]}
            def fetch_articles(self,urls,objective):return {"results":[row(URL,TITLE,BODY) for u in urls if u==URL]}
        with patch("public_partner.HUBS",[]),patch("signal_engine.signals",return_value=None):
            r=Desk(lambda:Client(),google_factory=lambda:G(fetch=lambda u:b"")).research(PKG,deep=True,economical=True)
        self.assertEqual(r["recommendation"]["angle"],ANGLE,r["evidence"])
        from streamlit.testing.v1 import AppTest
        from qa_budget import PublicBudget
        with patch.dict(os.environ,{"PUBLISHER_SIGNAL_PUBLIC_QA":"1"}),patch("signal_engine.Desk.research",return_value=r),patch("qa_budget.PUBLIC_BUDGET",PublicBudget(gap=0)):
            at=AppTest.from_file("streamlit_app.py").run(timeout=30)
            next(w for w in at.text_input if w.label.startswith("Android package")).set_value(PKG)
            next(w for w in at.button if w.label=="Research").click().run(timeout=30)
            self.assertFalse(at.exception)
            opener=next(w for w in at.text_area if w.label=="LinkedIn opener (draft only)").value
            self.assertIn("purchase",opener.lower())
            self.assertLessEqual(len(opener),300)
            self.assertNotIn("AdMob",opener)
            self.assertNotIn("43%",opener)
