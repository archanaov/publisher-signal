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
                "/country-metrics-history":[],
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


class CountryHistoryOpener(unittest.TestCase):
    def test_country_history_is_only_requested_for_ad_signal(self):
        for ads in [False,True]:
            calls=[]
            def retrieve(ident,suffix,token):
                calls.append(suffix)
                if suffix=="":return {"store_id":ident,"ad_supported":ads}
                return []
            r=signals("a.b","a"*40,True,retrieve)
            self.assertEqual("/country-metrics-history" in calls,ads)
            self.assertEqual(r["calls"],5 if ads else 4)
    def test_comparable_estimate_informs_pitch_not_traffic_share(self):
        from datetime import datetime,timezone,timedelta
        from appgoblin import extract_summary
        from pitch import ranked_suggest
        latest=datetime.now(timezone.utc).date()-timedelta(days=7)
        rows=[{"country":c,"weekly_installs":v,"week_start":(latest-timedelta(days=7*i)).isoformat()}
              for c,v in [("IN",500),("US",200),("BR",150)] for i in range(4)]
        geo=extract_summary(rows,"country_history")
        self.assertEqual(geo["top_country"],"IN")
        self.assertEqual(geo["status"],"estimated")
        app={"app":"Example Reader","source":"https://example.com","ads_disclosed":True}
        ag={"source":"https://appgoblin.info/apps/example.reader","summaries":{"country_history":geo}}
        result=ranked_suggest(app,[],ag)
        self.assertEqual(result["angle"],"Regional demand matched to recent estimated installs")
        self.assertIn("India",result["linkedin_opener"])
        self.assertIn("priority market",result["linkedin_opener"])
        self.assertIn("installs",result["why"])
        self.assertNotIn("AppGoblin",result["linkedin_opener"])
        self.assertIn("not traffic share",result["why"])
        self.assertNotIn("traffic is",result["linkedin_opener"])
        geo["status"]="partial"
        result=ranked_suggest(app,[],ag)
        self.assertNotEqual(result["angle"],"Regional demand matched to recent estimated installs")
        self.assertNotIn("India",result["linkedin_opener"])


class AppGoblinQuota(unittest.TestCase):
    def test_daily_zero_stops_next_app_without_second_network_call(self):
        import appgoblin
        from unittest.mock import patch,MagicMock
        h=MagicMock()
        h.__enter__.return_value=h
        h.headers={"X-RateLimit-Daily-Remaining":"0"}
        h.read.return_value=b'{"store_id":"a.b"}'
        from geo_batch import QuotaGate
        with patch.object(appgoblin,"SHARED_GATE",QuotaGate()),patch("appgoblin.build_opener") as opener:
            opener.return_value.open.return_value=h
            first=signals("a.b","a"*40,True,appgoblin.get)
            second=signals("c.d","a"*40,True,appgoblin.get)
            self.assertEqual(first["calls"],1)
            self.assertEqual(second["calls"],0)
            self.assertEqual(second["status"],"unavailable")
            self.assertEqual(opener.return_value.open.call_count,1)

    def test_geo_batch_and_analysis_share_zero_quota(self):
        import appgoblin
        from geo_batch import QuotaGate, GeoAPI
        from unittest.mock import patch, MagicMock
        gate=QuotaGate()
        h=MagicMock()
        h.__enter__.return_value=h
        h.headers={"X-RateLimit-Monthly-Remaining":"0"}
        h.read.return_value=b'[]'
        op=MagicMock()
        op.open.return_value=h
        GeoAPI("a"*40,opener=op,gate=gate).fetch("a.b")
        with patch.object(appgoblin,"SHARED_GATE",gate),patch("appgoblin.build_opener") as opener:
            result=signals("c.d","a"*40,True,appgoblin.get)
            self.assertEqual(result["calls"],0)
            opener.assert_not_called()
