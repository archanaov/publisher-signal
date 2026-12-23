import unittest
from datetime import datetime, timedelta, timezone
from pitch import ranked_suggest, trend_snapshot
from signal_engine import store_signals
from source_catalog import CATALOG,catalog_matches,catalog_search

def trend():
    d=datetime.now(timezone.utc).date()
    latest=d-timedelta(days=d.weekday()+7)
    return [{"Week beginning": (latest-timedelta(days=i*7)).isoformat(),"Weekly Active Users": 1400 if i<4 else 1000,
             "Weekly Installs":150 if i<4 else 100,"Weekly Ad Revenue":90 if i<4 else 100} for i in range(8)]

class Selection(unittest.TestCase):
    def setUp(self):
        self.app={"app":"Example Game","publisher":"Example Games","source":"https://example.net/store",
                  "ads_disclosed":True}
        self.ag={"source":"https://appgoblin.info/apps/example.app","summaries":{
            "weekly_global_estimates":{"weeks":trend()},"sdk_scan":{"detections":{"Mediation":["admob.com"]}}}}
    def test_trend_outweighs_sdk_and_is_cited(self):
        result=ranked_suggest(self.app,[],self.ag)
        self.assertEqual(result["angle"],"Earn more from growing usage")
        self.assertIn("keeping pace with engagement",result["opener"])
        self.assertNotIn("AppGoblin",result["opener"])
        self.assertNotIn("AdMob",result["opener"])
        self.assertTrue(any(o["angle"]=="AdMob waterfall fit" for o in result["alternatives"]))
    def test_hybrid_precise_placement_and_product_focus(self):
        self.app.update(store_signals("Contains ads · In-app purchases. Watch an ad to get a hint."))
        result=ranked_suggest(self.app,[],self.ag,"Product / engineering")
        self.assertEqual(result["angle"],"Yield on a documented placement")
        self.assertIn("hint",result["opener"])
        self.assertIn("purchase conversion",result["opener"])
        self.assertIn("load time",result["opener"])
    def test_sdk_conditional_only(self):
        self.ag["summaries"].pop("weekly_global_estimates")
        result=ranked_suggest(self.app,[],self.ag)
        self.assertNotIn("AdMob",result["opener"])
        self.assertTrue(any(o["angle"]=="AdMob waterfall fit" for o in result["alternatives"]))
        self.assertNotIn("India",result["opener"])
    def test_performance_count_only_from_exact_listing_review_section(self):
        v=store_signals("Marketing says fewer crashes.\nDownload size: 29 MB\n## Ratings and reviews\nOne review: lag.\n## Developer")
        self.assertEqual(v["review_keywords"],["lag"])
        self.assertEqual(v["listing_size"],"29 MB")
        self.assertEqual(store_signals("Marketing says fewer crashes.")["review_keywords"],[])
    def test_incomplete_and_conflicting_trends(self):
        rows=trend()
        self.assertIsNone(trend_snapshot(rows[:-1]))
        self.assertIsNone(trend_snapshot(rows+[dict(rows[0],**{"Weekly Installs":999})]))
    def test_acquisition_study_and_sdk_work_together_without_claiming_yield(self):
        self.ag["summaries"].pop("weekly_global_estimates")
        case={"scope":"Example Game","_text":"ROAS and payback after installs","monetization":False,"acquisition":True,
              "exact_app":True,"date":None,"source":"https://example.net/study"}
        got=ranked_suggest(self.app,[case],self.ag)
        self.assertEqual(got["angle"],"Improve acquisition payback without more ads")
        self.assertIn("If AdMob is still",got["opener"])
        self.assertEqual(len(got["sources"]),3)
    def test_positive_model_ad_revenue_even_without_ad_disclosure(self):
        self.app["ads_disclosed"]=False
        self.ag["summaries"]["summary"]={"metrics":{"Estimated monthly ad revenue (USD)":200}}
        got=ranked_suggest(self.app,[],self.ag)
        self.assertEqual(got["angle"],"Earn more from growing usage")
        self.assertIn("ad revenue",got["opener"])
    def test_sdk_only_does_not_assert_active_ads(self):
        self.app["ads_disclosed"]=False
        self.ag["summaries"].pop("weekly_global_estimates")
        got=ranked_suggest(self.app,[],self.ag)
        self.assertEqual(got["level"],"qualification")
        self.assertIn("ad monetization",got["opener"])
        self.assertNotIn("brand partnerships",got["opener"])
    def test_financial_app_pitches_demand_not_sponsorship(self):
        self.app.update(app="Investment Simulator",iap_disclosed=True)
        self.ag["summaries"].pop("weekly_global_estimates")
        got=ranked_suggest(self.app,[],self.ag)
        self.assertEqual(got["angle"],"Finance advertiser demand")
        self.assertIn("brokerages",got["opener"])
        self.assertIn("yield",got["opener"])
    def test_daily_games_and_membership_beat_generic_sdk(self):
        self.app.update(store_signals("Contains ads. Enjoy daily puzzles. VIP membership includes members-only games."))
        got=ranked_suggest(self.app,[],self.ag)
        self.assertIn("protecting membership",got["angle"])
        self.assertIn("daily games",got["opener"])
        self.assertNotIn("AdMob",got["opener"])
    def test_provider_ad_supported_is_not_store_disclosure(self):
        self.app["ads_disclosed"]=False
        self.ag["summaries"].pop("weekly_global_estimates")
        self.ag["summaries"]["summary"]={"ad_supported":True,"metrics":{}}
        got=ranked_suggest(self.app,[],self.ag)
        self.assertEqual(got["level"],"qualification")
        self.assertIn("verify current app availability",got["angle"].lower())
        self.assertNotIn("The store discloses ads",got["why"])
    def test_chart_is_not_traffic_share(self):
        self.ag["summaries"].pop("weekly_global_estimates")
        self.ag["summaries"]["charts"]={"markets":{"India":6,"United States":1}}
        got=ranked_suggest(self.app,[],self.ag)
        self.assertIn("If India is still a priority",got["opener"])
        self.assertNotIn("charted in India",got["opener"])
        self.assertIn("chart visibility",got["why"])
        self.assertNotIn("traffic",got["opener"])
    def test_funding_cannot_be_a_yield_claim(self):
        result=ranked_suggest(self.app,[{"context_only":True}])
        self.assertEqual(result["angle"],"Qualify first")
    def test_catalog_links_and_exact_match(self):
        self.assertGreater(len(CATALOG),40)
        self.assertTrue(catalog_search("bitkraft","Funding and launches"))
        self.assertTrue(catalog_matches("Alarmy","Delightroom"))
        self.assertFalse(catalog_matches("Vaguely Similar Alarm","Other Publisher"))
        self.assertEqual(len({row[2] for row in CATALOG}),len(CATALOG))
