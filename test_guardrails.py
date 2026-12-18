import unittest
from urllib.error import HTTPError
from appgoblin import signals
from pitch import suggest

class Guards(unittest.TestCase):
    def test_free_not_enabled_by_token_alone(self):
        def no(*args): self.fail("Unexpected API call")
        self.assertEqual(signals("a.b", "a"*40,False,no)["status"],"disabled")
    def test_unauthorized_or_pay_wall_stops(self):
        def no(*args): raise HTTPError("https://appgoblin.info",402,"Payment required",{},None)
        result=signals("a.b","a"*40,True,no)
        self.assertEqual(result["calls"],1)
        self.assertEqual(result["status"],"unavailable")
    def test_no_market_guess_without_evidence(self):
        got=suggest({"app":"Example App","source":"https://example.net","ads_disclosed":True},[])
        self.assertEqual(got["level"],"qualification")
        self.assertNotIn("India",got["opener"])
    def test_do_not_map_ua_to_ad_revenue_proof(self):
        case={"scope":"Example App","_text":"retargeting lapsed players","monetization":False,"acquisition":True,
              "exact_app":True,"date":None,"source":"https://example.net/study"}
        got=suggest({"app":"Example App","ads_disclosed":True},[case])
        self.assertIn("not in-app ad performance",got["why"])
        self.assertEqual(got["angle"],"Returning-player payback")

class AppGoblinSchema(unittest.TestCase):
    def test_read_documented_schema(self):
        def example(ident,suffix,token):
            return {
                "":{"store_id":ident,"installs_weekly":23,"weekly_active_users":60},
                "/sdks":{"company_categories":{"Mediation Platforms":{"example.net":{}}}},
                "/ranks":[{"country":"IN","best_rank":11}],
                "/global-metrics-history":[{"week_start":"2026-12-01T00:00:00","weekly_installs":23,"weekly_ad_revenue":5}],
            }[suffix]
        result=signals("a.b","a"*40,True,example)
        self.assertEqual(result["summaries"]["summary"]["metrics"]["Estimated weekly installs"],23)
        self.assertEqual(result["summaries"]["weekly_global_estimates"]["weeks"][0]["Weekly Ad Revenue"],5)
        self.assertIn("example.net",result["summaries"]["sdk_scan"]["detections"]["Mediation Platforms"])
        self.assertEqual(result["summaries"]["charts"]["markets"],{"India":11})
    def test_cross_app_response_is_rejected(self):
        result=signals("a.b","a"*40,True,lambda *_:{"store_id":"c.d","installs_weekly":999})
        self.assertEqual(result["calls"],1)
        self.assertEqual(result["status"],"unavailable")
