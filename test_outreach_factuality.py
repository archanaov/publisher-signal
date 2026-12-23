import unittest
from pitch import ranked_suggest,outreach_context_allowed
from test_pitch_selection import trend
class Factuality(unittest.TestCase):
    def test_chart_is_internal_not_external_claim(self):
        i={"app":"Sample Utility","publisher":"Studio","ads_disclosed":True,"source":"https://example.org/app"}
        report={"source":"https://appgoblin.info/apps/sample","summaries":{"charts":{"markets":{"India":1}}}}
        r=ranked_suggest(i,[],report)
        self.assertEqual(r["angle"],"Regional demand where the app has charted")
        for k in ("opener","linkedin_opener"):
            self.assertIn("India",r[k]);self.assertNotIn("charted",r[k]);self.assertNotIn("AppGoblin",r[k])
    def test_model_only_ad_mix_stays_conditional(self):
        i={"app":"Sample Game","publisher":"Studio","ads_disclosed":False,"source":"https://example.org/app"}
        ag={"source":"https://appgoblin.info/apps/sample","summaries":{"summary":{"metrics":{"Estimated weekly installs":600,"Estimated monthly installs":2400,"Estimated monthly active users":15000,"Estimated monthly ad revenue (USD)":900,"Estimated monthly IAP revenue (USD)":100}}}}
        r=ranked_suggest(i,[],ag)
        self.assertIn("protecting purchases",r["angle"])
        for k in ("opener","linkedin_opener"):
            self.assertNotIn("continuing to attract",r[k]);self.assertNotIn("earning from both",r[k]);self.assertNotIn("AppGoblin",r[k])
    def test_product_fallback_beats_mediation(self):
        ag={"source":"https://appgoblin.info/apps/sample","summaries":{"summary":{"metrics":{"Estimated monthly active users":52000,"Estimated monthly installs":1000,"Estimated monthly ad revenue (USD)":300}},"sdk_scan":{"detections":{"Mediation":["admob.com"]}}}}
        identity={"app":"Sample Alarm","publisher":"Studio","ads_disclosed":True,"source":"https://example.org/app","product_features":{"alarm_utility":True}}
        r=ranked_suggest(identity,[],ag)
        self.assertIn("wake-up",r["linkedin_opener"]);self.assertNotIn("AppGoblin",r["linkedin_opener"])
        self.assertNotRegex(r["linkedin_opener"],r"(?i)(?:you use|your current) AdMob")
    def test_preview_no_case_claim(self):
        i={"app":"Sample Game","publisher":"Studio","ads_disclosed":True,"source":"https://example.org/app"}
        e={"scope":"Sample Game","source":"https://example.org/case","monetization":True,"acquisition":False,"exact_app":True,"date":"2026-08-01","read_mode":"search preview","_text":"Sample Game improved ad revenue through auction and bidding."}
        r=ranked_suggest(i,[e])
        self.assertNotEqual(r["source"],e["source"]);self.assertNotIn("I read",r["opener"])
    def test_operator_context_does_not_leak_tool(self):
        self.assertFalse(outreach_context_allowed("AppGoblin estimates 28% growth","https://example.org"))
        self.assertFalse(outreach_context_allowed("Your app grew","https://appgoblin.info/apps/sample"))
        self.assertTrue(outreach_context_allowed("I read your recent AdMob case study","https://admob.google.com/home/resources/case"))
