"""Source-backed historical contract feasibility replay; current terms unverified."""
import unittest
from signal_engine import Desk
from opportunity_reasoning import historical_supplier_constraint
from unittest.mock import patch
APP="Fastlane: Road to Revenge";OWNER="Offroad Games";ID="com.spaceapegames.fastlane"
URL="https://unity.com/resources/space-ape"
STORE="https://play.google.com/store/apps/details?id="+ID
TITLE="Breaking away from the pack"
BODY="Space Ape worked with Unity during development of Fastlane: Road to Revenge, and through to monetization. Working with Unity as its exclusive ad supplier helped balance in-app purchases and rewarded video ads. Ad revenue increased, and retention was steady."

def row(u,t,b):return {"url":u,"title":t,"excerpts":[b]}
class Client:
    def search(self,objective,queries):
        if "exact official Google Play" in objective:
            return {"results":[row(STORE,APP+" - Apps on Google Play",f"[{OWNER}](https://play.google.com/store/apps/dev?id=22)\nContains ads\nIn-app purchases. Race other drivers.")]}
        return {"results":[row(URL,TITLE,BODY)]}
    def fetch_articles(self,urls,objective):
        return {"results":[row(URL,TITLE,BODY)] if URL in urls else []}
class HistoricalConstraintTests(unittest.TestCase):
    def test_identity_and_negative_cases(self):
        identity={"app":APP,"publisher":OWNER}
        self.assertEqual(historical_supplier_constraint(identity,TITLE,BODY),{"current_listing_publisher_mentioned":False})
        self.assertEqual(historical_supplier_constraint(dict(identity,publisher="Space Ape"),TITLE,BODY),{"current_listing_publisher_mentioned":True})
        for body in (BODY.replace("Working","Considering working"), BODY.replace("exclusive","non-exclusive"),BODY.replace("Fastlane: Road to Revenge","Other Game"),BODY.replace("Road to Revenge","Road to Revenge 2")):
            self.assertIsNone(historical_supplier_constraint(identity,TITLE,body))
    def test_full_source_replay_holds_pitch(self):
        with patch("signal_engine.signals",return_value=None):
            r=Desk(lambda:Client()).research(ID,deep=True)
        self.assertEqual(r["article_check"]["matched"],1)
        self.assertEqual(r["recommendation"]["angle"],"Hold: confirm commercial eligibility")
        self.assertTrue(r["recommendation"]["hold_outreach"])
        self.assertEqual(r["recommendation"]["source"],URL)
        self.assertIn("does not establish an agreement",r["recommendation"]["why"])
