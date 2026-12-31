"""Offline source-backed replay, not live availability or current performance."""
import unittest
from signal_engine import Desk, partner_named_app_case, mediation_quality_outcome
from unittest.mock import patch
APP="Wordaily-With No Daily Limit"
OWNER="Pandas of Caribbean Limited"
ID="com.wordle.wordlegame.today.word.puzzle.game"
URL="https://admob.google.com/home/resources/pandas-of-caribbean-switches-to-admob-mediation-and-reports-a-30-percentage-increase-in-roi/"
STORE="https://play.google.com/store/apps/details?id="+ID
TITLE="Pandas of Caribbean switches to AdMob Mediation and reports a 30% increase in ROI"
# Condensed paraphrase of the read partner case (not independent current analytics).
BODY="Pandas of Caribbean depends on in-app advertising for over 90% of total revenue. The company managed several platforms and complex workflows, with inconsistent user experiences. Pandas tested AdMob Mediation on Wordaily, one of their largest titles. They moved all traffic onto one platform for better ad quality and revenue growth. Improved Day 1 retention and total revenue growth."
class MediationQuality(unittest.TestCase):
    def test_identity_and_outcome(self):
        i={"app":APP,"publisher":OWNER}
        self.assertTrue(partner_named_app_case(i,TITLE,BODY,ID))
        self.assertFalse(partner_named_app_case(dict(i,app=APP+" Pro"),TITLE,BODY,ID))
        self.assertFalse(partner_named_app_case(dict(i,publisher="Other Studio"),TITLE,BODY,ID))
        self.assertFalse(partner_named_app_case(i,TITLE,BODY.replace("Wordaily","Wordaily 2"),ID))
        self.assertFalse(partner_named_app_case(i,TITLE,BODY.replace("tested","plans to test"),ID))
        self.assertTrue(mediation_quality_outcome(BODY))
        self.assertFalse(mediation_quality_outcome(BODY.replace("in-app advertising","purchases")))
        self.assertFalse(mediation_quality_outcome(BODY.replace("tested","plans to test")))
    def test_full_case_identity_and_strategy(self):
        def row(u,t,b):return {"url":u,"title":t,"excerpts":[b]}
        class Client:
            def search(self,objective,queries):
                if "exact official Google Play" in objective:
                    return {"results":[row(STORE,APP+" - Apps on Google Play",f"[{OWNER}](https://play.google.com/store/apps/dev?id=22)\nContains ads\nIn-app purchases. Solve the word puzzle.")]}
                return {"results":[row(URL,TITLE,BODY)]}
            def fetch_articles(self,urls,objective):
                return {"results":[row(URL,TITLE,BODY)] if URL in urls else []}
        with patch("signal_engine.signals",return_value=None):
            r=Desk(lambda:Client()).research(ID,deep=True)
        rec=r["recommendation"]
        self.assertEqual(rec["angle"],"Historical mediation consolidation and ad quality",r["evidence"])
        self.assertEqual(rec["source"],URL)
        self.assertIn("operational workload",rec["decision"]["validation"])
        self.assertIn("another mediation platform", rec["opener"])
if __name__=="__main__":unittest.main()
