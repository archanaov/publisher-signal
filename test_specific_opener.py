import unittest
from pitch import ranked_suggest
from signal_engine import exact_listing, store_signals, clean_store_title

class SpecificSignals(unittest.TestCase):
    def test_localized_title(self):
        for title in ("Road Legends - Apl di Google Play","Road Legends - Apps on Google Play","Road Legends – Apps bei Google Play"):
            self.assertEqual(clean_store_title(title),"Road Legends")
        self.assertEqual(clean_store_title("Road Legends - City Tour"),"Road Legends - City Tour")
    def test_update_after_reviews_and_mature_audience(self):
        listing="""[Example Studio](https://play.google.com/store/apps/dev?id=123)
Contains ads In-app purchases
Drive cars around the open world. Complete driving missions and perform stunts.
## Ratings and reviews
Great controls.
## What's new
New stunt levels added
Improved performance
## App support
Some text
"""
        ident=exact_listing([{"url":"https://play.google.com/store/apps/details?id=example.drive","title":"Road Legends - Apl di Google Play","_text":listing}],"example.drive")
        self.assertEqual(ident["app"],"Road Legends")
        self.assertTrue(ident["product_features"]["performance_update"])
        self.assertTrue(ident["product_features"]["stunt_update"])
        ag={"source":"https://appgoblin.info/apps/example.drive","summaries":{"summary":{"metrics":{
            "Estimated monthly active users":300000,"Estimated monthly installs":4000,"Estimated weekly installs":900,
            "Estimated monthly ad revenue (USD)":7000,"Estimated monthly IAP revenue (USD)":3000}},
            "sdk_scan":{"ad_vendor_count":8,"detections":{"Mediation":["admob.com"]}}}}
        result=ranked_suggest(ident,[],ag)
        self.assertEqual(result["angle"],"Established gameplay audience: yield and performance")
        self.assertIn("stunt levels",result["linkedin_opener"])
        self.assertIn("under-35KB custom adapter",result["linkedin_opener"])
        self.assertIn("If AdMob is still",result["linkedin_opener"])
        self.assertNotIn("Google Play",result["linkedin_opener"])
        self.assertIn("not a verified retention cohort",result["why"])
        # The same numbers for a generic product cannot fabricate game mechanics.
        generic={"app":"Example Tool","source":ident["source"],"ads_disclosed":True}
        self.assertNotIn("stunt",ranked_suggest(generic,[],ag)["linkedin_opener"])
        # A newly acquired audience with the same hybrid distribution chooses a different angle.
        ag["summaries"]["summary"]["metrics"]["Estimated monthly active users"]=10000
        result=ranked_suggest(ident,[],ag)
        self.assertNotEqual(result["angle"],"Established gameplay audience: yield and performance")
    def test_review_is_not_release_note(self):
        got=store_signals("Drive cars.\n## Ratings and reviews\nThe game needs improved performance and new stunt levels.")
        self.assertFalse(got["product_features"]["performance_update"])
        self.assertFalse(got["product_features"]["stunt_update"])
    def test_merge_specific_vs_mature_driving(self):
        idn={"app":"Example Merge","source":"https://example.com","ads_disclosed":True,**store_signals("Merge items and solve puzzles to reveal the story. In-app purchases.")}
        ag={"source":"https://appgoblin.info/apps/example.merge","summaries":{"summary":{"metrics":{
            "Estimated monthly active users":12000,"Estimated monthly installs":2800,"Estimated weekly installs":700,
            "Estimated monthly ad revenue (USD)":640,"Estimated monthly IAP revenue (USD)":360}}}}
        result=ranked_suggest(idn,[],ag)
        self.assertEqual(result["angle"],"Merge progression: preserve purchase conversion")
        self.assertIn("merge progression",result["linkedin_opener"])


    def test_appropriate_usp_varies_with_mediation_and_business(self):
        base={"app":"Example Game","source":"https://example.com","ads_disclosed":True,"product_features":{"performance_update":True}}
        ag={"source":"https://appgoblin.info/apps/example.game","summaries":{"summary":{"metrics":{"Estimated monthly active users":90000,"Estimated monthly installs":5000,"Estimated monthly ad revenue (USD)":5000,"Estimated monthly IAP revenue (USD)":1000}},"sdk_scan":{"detections":{"Mediation":["applovin.com"]}}}}
        max_result=ranked_suggest(base,[],ag)
        self.assertIn("If AppLovin MAX is still",max_result["linkedin_opener"])
        self.assertNotIn("35KB",max_result["linkedin_opener"])
        ag["summaries"]["sdk_scan"]["detections"]["Mediation"]=["admob.com","applovin.com"]
        multi=ranked_suggest(base,[],ag)
        self.assertIn("fail-safe",multi["linkedin_opener"])
        self.assertNotIn("If AdMob",multi["linkedin_opener"])
        self.assertNotIn("If AppLovin",multi["linkedin_opener"])
        finance=dict(base,app="Investment Simulator",product_features={})
        ag["summaries"]["summary"]["metrics"].pop("Estimated monthly active users")
        got=ranked_suggest(finance,[],ag)
        self.assertIn("brokerages",got["linkedin_opener"])
        self.assertEqual(got["selected_usp"]["key"],"Financial advertiser verticals")
