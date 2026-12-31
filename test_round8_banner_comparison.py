import unittest
from unittest.mock import patch
from signal_engine import Desk, partner_named_app_case
from pitch import ranked_suggest

URL="https://admob.google.com/home/resources/candy-games-doubles-revenue-and-boosts-30-percentage-retention-with-admob-and-firebase/"
APP="Fast&Grand: Car Driving Game"
OWNER="CANDY GAMES LTD."
ID="com.CandyGaming.CarGame"
STORE="https://play.google.com/store/apps/details?id="+ID
TITLE="Candy Games doubles revenue and boosts retention"
# Condensed paraphrase of the read public case, not a live web request.
BODY='Candy Games develops interactive games. Their title, "Fast & Grand", is a multiplayer racing game. The team ran A/B tests to implement banner ads. Ad revenue grew while they protected user experience. Banners generated as much revenue as interstitials. Retention also improved.'
class BannerComparison(unittest.TestCase):
    def test_partner_identity_is_category_and_owner_bound(self):
        i={"app":APP,"publisher":OWNER}
        self.assertTrue(partner_named_app_case(i,TITLE,BODY,ID))
        self.assertFalse(partner_named_app_case(dict(i,publisher="Different Studio"),TITLE,BODY,ID))
        self.assertFalse(partner_named_app_case(dict(i,app=APP+" Pro"),TITLE,BODY,ID))
        self.assertFalse(partner_named_app_case(i,TITLE,BODY.replace("racing game","photo editor"),ID))
    def test_full_replayed_collector_retrieves_owner_titled_case(self):
        def row(u,t,b):return {"url":u,"title":t,"excerpts":[b]}
        class Client:
            def search(self,objective,queries):
                if "exact official Google Play" in objective:
                    return {"results":[row(STORE,APP+" - Apps on Google Play",f"[{OWNER}](https://play.google.com/store/apps/dev?id=22)\nContains ads\nIn-app purchases. Drive cars and race with other players.")]}
                return {"results":[row(URL,TITLE,BODY)]}
            def fetch_articles(self,urls,objective):
                return {"results":[row(URL,TITLE,BODY)] if URL in urls else []}
        with patch("signal_engine.signals",return_value=None):
            r=Desk(lambda:Client()).research(ID,deep=True)
        self.assertEqual(r["recommendation"]["source"],URL,r["evidence"])
        self.assertEqual(r["recommendation"]["angle"],"Historical banner versus fullscreen yield")
        self.assertTrue(r["recommendation"]["case_exact_app"])
        self.assertIn("fullscreen frequency",r["recommendation"]["decision"]["validation"])
        self.assertIn("banner",r["recommendation"]["linkedin_opener"])
    def test_not_selected_for_proposed_or_context_only_comparison(self):
        i={"app":APP,"publisher":OWNER,"ads_disclosed":True,"iap_disclosed":True}
        row={"source":URL,"scope":APP,"date":"","exact_app":True,"acquisition":False,"monetization":True,"read_mode":"page text","_text":BODY}
        for altered in (dict(row,context_only=True),dict(row,_text=BODY.replace("The team ran A/B tests","The team plans A/B tests"))):
            self.assertNotEqual(ranked_suggest(i,[altered])["angle"],"Historical banner versus fullscreen yield")
