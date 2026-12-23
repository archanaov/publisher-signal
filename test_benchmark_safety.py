import unittest
from pitch import ranked_suggest
from signal_engine import store_signals, Desk
from appgoblin import extract_summary
from unittest.mock import patch

class BenchmarkSafety(unittest.TestCase):
    def setUp(self):
        self.idn={"app":"Example Quest","publisher":"Example Studio","source":"https://example.org/listing","ads_disclosed":True,"iap_disclosed":True}
        self.ag={"source":"https://appgoblin.info/apps/example.quest","summaries":{"summary":{"metrics":{"Estimated monthly active users":1000,"Estimated monthly ad revenue (USD)":100,"Estimated monthly IAP revenue (USD)":300}}}}
    def test_removed_even_with_modeled_revenue(self):
        self.ag["summaries"]["summary"]["market_status"]="REMOVED"
        self.assertEqual(ranked_suggest(self.idn,[],self.ag)["angle"],"Hold: verify current app availability")
    def test_cached_listing_no_current_activity(self):
        self.ag["summaries"]["summary"]["metrics"]={}
        self.assertEqual(ranked_suggest(self.idn,[],self.ag)["level"],"qualification")
    def test_no_provider_allows_store_research(self):
        x=ranked_suggest(self.idn,[],{"status":"disabled","summaries":{}})
        self.assertNotEqual(x["angle"],"Hold: verify current app availability")
    def test_market_status_recognized(self):
        s=extract_summary({"market_status":"REMOVED","app_name":"Old App"},"summary")
        self.assertEqual(s["market_status"],"REMOVED")
    def test_developer_brand_and_footer_do_not_invent_combat(self):
        i=store_signals("Battle Studios LLC\n## About this game\nCustomize car gear. Explore open world driving missions.\n## Similar games\nFight battles and upgrade armor.")
        self.assertTrue(i["product_features"]["driving_missions"])
        self.assertFalse(i["product_features"]["battle_progression"])
    def test_battle_progression(self):
        self.idn.update(store_signals("In-app purchases. Fight battles, upgrade armor and use potions."))
        d=ranked_suggest(self.idn,[],self.ag)
        self.assertIn("battle progression",d["angle"].lower())
        self.assertIn("outside combat",d["linkedin_opener"])
    def test_survival_defence(self):
        self.idn.update(store_signals("Survive until dawn in your room, defend against monsters."))
        self.idn["iap_disclosed"]=False
        self.ag["summaries"]["summary"]["metrics"]["Estimated monthly IAP revenue (USD)"]=0
        d=ranked_suggest(self.idn,[],self.ag)
        self.assertIn("end-of-run",d["angle"])
        self.assertIn("if you have them",d["linkedin_opener"])
    def test_liveops_no_ad_result_claim(self):
        row={"scope":"Example Quest","source":"https://example.org/liveops","exact_app":True,
             "liveops_signal":True,"read_mode":"page text","monetization":False,"acquisition":False,"context_only":False}
        d=ranked_suggest(self.idn,[row],self.ag)
        self.assertEqual(d["angle"],"Segmented LiveOps: monetize non-payers")
        self.assertIn("paying and non-paying",d["linkedin_opener"])
        self.assertNotIn("AdMob",d["linkedin_opener"])
        self.assertIn("not proof of an ad-revenue issue",d["why"])

    @patch("signal_engine.signals",return_value={"source":"https://appgoblin.info/apps/example.sweets","summaries":{
        "summary":{"metrics":{"Estimated monthly active users":1000,"Estimated monthly ad revenue (USD)":100,"Estimated monthly IAP revenue (USD)":300}}}})
    def test_liveops_case_discovery_exact_base_title(self,_):
        url="https://example.net/blog/segmented-campaign"
        body=("Example Sweets implemented LiveOps monetization campaigns through the partner platform. "
              "The team segmented offers for paying and non-paying players by player level and scheduled special seasonal events. "
              "The case study describes launching offers, not advertising revenue.")
        class C:
            def search(self,objective,queries):
                if "exact official Google Play" in objective:
                    return {"results":[{"url":"https://play.google.com/store/apps/details?id=example.sweets",
                        "title":"Example Sweets™ Cooking Games - Apps on Google Play",
                        "excerpts":["[Example Studio](https://play.google.com/store/apps/dev?id=123) Contains ads In-app purchases."]}]}
                if "individual public articles" in objective:
                    return {"results":[{"url":url,"title":"Example Sweets LiveOps monetization campaigns","excerpts":[body]}]}
                return {"results":[]}
            def fetch_articles(self,urls,objective):
                return {"results":[{"url":url,"title":"Example Sweets LiveOps monetization campaigns","full_content":body}]}
        got=Desk(C).research("example.sweets")
        self.assertEqual(got["recommendation"]["angle"],"Segmented LiveOps: monetize non-payers")
        self.assertIn("paying and non-paying",got["recommendation"]["linkedin_opener"])
