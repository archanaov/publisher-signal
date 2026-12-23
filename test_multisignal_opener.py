import unittest
from pitch import ranked_suggest
from appgoblin import extract_summary
from test_pitch_selection import trend

class MultiSignal(unittest.TestCase):
    def setUp(self):
        self.id={"app":"Example Merge: Story","ads_disclosed":True,"iap_disclosed":True,"source":"https://example.org/listing"}
        self.ag={"source":"https://appgoblin.info/apps/example.merge","summaries":{
            "summary":{"metrics":{"Estimated monthly ad revenue (USD)":640,"Estimated monthly IAP revenue (USD)":360,
                                  "Estimated weekly installs":700,"Estimated monthly installs":2800,
                                  "Estimated monthly active users":12000}},
            "sdk_scan":{"detections":{"Mediation":["admob.com","applovin.com","unity.com"]},"ad_vendor_count":12}}}
    def test_hybrid_continuing_acquisition_beats_admob(self):
        x=ranked_suggest(self.id,[],self.ag)
        self.assertEqual(x["angle"],"Improve yield per player while protecting purchases")
        self.assertIn("64%",x["why"])
        self.assertIn("per player",x["linkedin_opener"])
        self.assertIn("purchases",x["linkedin_opener"])
        self.assertNotIn("64%",x["linkedin_opener"])
        self.assertLess(len(x["linkedin_opener"].split()),45)
    def test_actual_usage_and_revenue_trend_wins_over_mix(self):
        self.ag["summaries"]["weekly_global_estimates"]={"weeks":trend()}
        x=ranked_suggest(self.id,[],self.ag)
        self.assertEqual(x["angle"],"Earn more from growing usage")
        self.assertNotIn("AppGoblin",x["linkedin_opener"])
        self.assertIn("keeping pace with engagement",x["linkedin_opener"])
    def test_verified_issuer_report_can_beat_appgoblin_hybrid_candidate(self):
        report={"business_report":True,"business_signal":"mature_game_lifecycle","period":"H1 2026",
                "scope":"Example Studios","source":"https://example.org/interim","date":"2026-09-01","exact_app":True}
        x=ranked_suggest(self.id,[report],self.ag)
        self.assertIn("H1 2026",x["linkedin_opener"])
        self.assertIn("long-running",x["linkedin_opener"])
        self.assertTrue(any("protecting purchases" in y["angle"] for y in x["alternatives"]))
    def test_missing_iap_is_not_zero(self):
        del self.ag["summaries"]["summary"]["metrics"]["Estimated monthly IAP revenue (USD)"]
        x=ranked_suggest(self.id,[],self.ag)
        self.assertNotEqual(x["angle"],"Ad-led revenue efficiency")
        self.assertNotIn("64%",x["why"])
    def test_optional_numeric_signal_without_assuming_missing(self):
        s=extract_summary({"installs":344000,"weekly_installs":753,"rating":4.33},"summary")["metrics"]
        self.assertEqual(s["Estimated weekly installs"],753)
        self.assertEqual(s["Store average rating"],4.33)
        self.assertNotIn("Estimated monthly ad revenue (USD)",s)
