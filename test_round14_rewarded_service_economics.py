import unittest
from unittest.mock import patch
from case_actions import action_candidates
from signal_engine import Desk

A="Instabridge: WiFi Hotspot Map"
OWNER="Instabridge Sweden AB"
ID="com.instabridge.android"
STORE="https://play.google.com/store/apps/details?id="+ID
CASE="https://admob.google.com/home/resources/instabridge-boosts-revenue-by-ten-percent-with-rewarded-interstitial/"
# Original paraphrase of the independently read 2025 Google AdMob case.
BODY="Instabridge is Degoo's flagship app for affordable internet access, with a Wi-Fi map and eSIM. Its team implemented rewarded interstitial ads that allow users to gain internet access at no monetary cost by watching an ad. They adjusted ad frequency based on click-through rates. Overall revenue increased and retention improved. Publisher results 2025."
ANGLE="Historical rewarded connectivity access"

class RewardedServiceEconomics(unittest.TestCase):
    def test_action_distinguishes_cost_benefit_and_gating(self):
        c=dict(source=CASE,exact_app=True,monetization=True,read_mode="page text",_text=BODY)
        x=action_candidates(c,A)
        self.assertIn(ANGLE,[r[0] for r in x])
        for bad in [dict(c,context_only=True),dict(c,exact_app=False),dict(c,_text=BODY.replace("implemented","plans to implement")),dict(c,_text=BODY.replace("internet access at no monetary cost","virtual coins")),dict(c,_text=BODY.replace("adjusted ad frequency","adjusted layout"))]:
            self.assertNotIn(ANGLE,[r[0] for r in action_candidates(bad,A)])

    def test_complete_collector(self):
        def row(u,t,b):return dict(url=u,title=t,excerpts=[b],full_content=b)
        article=row(CASE,"Instabridge boosts revenue with rewarded interstitial",BODY)
        class Client:
            def search(self,objective,queries):
                if "exact official Google Play" in objective:return {"results":[row(STORE,A+" - Apps on Google Play",f"[{OWNER}](https://play.google.com/store/apps/dev?id=5766113960745724007)\nContains ads\nIn-app purchases\nMobile Internet, WiFi map and eSIM.")]}
                return {"results":[article]}
            def fetch_articles(self,urls,objective):return {"results":[article] if CASE in urls else []}
        with patch("signal_engine.signals",return_value=None):
            r=Desk(lambda:Client()).research(ID,deep=True)
        p=r["recommendation"]
        self.assertEqual(p["angle"],ANGLE,r["evidence"])
        self.assertEqual(p["source"],CASE)
        self.assertIn("connectivity costs",p["decision"]["validation"])
        self.assertIn("frequency",p["linkedin_opener"])
        self.assertNotIn("10%",p["linkedin_opener"])

    def test_sibling_app_cannot_inherit_short_brand_case(self):
        from signal_engine import case_matches_app_descriptor
        self.assertTrue(case_matches_app_descriptor(A,"Instabridge boosts revenue with rewarded interstitial",BODY,ID))
        self.assertFalse(case_matches_app_descriptor("Instabridge: eSIM + Internet","Instabridge boosts revenue with rewarded interstitial",BODY.replace("affordable internet access","affordable connectivity").replace(" and eSIM",""),"com.instabridge.android.mobiledata"))
