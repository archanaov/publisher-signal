import datetime as dt
import io
import json
import unittest
import urllib.error
from geo_batch import *

TODAY=dt.date(2026,12,22)
START=dt.date(2026,12,13)
def rows(country, counts, start=START):
    return [{"country":country,"week_start":str(start-dt.timedelta(days=7*i)),"weekly_installs":count}
            for i,count in enumerate(counts)]

class Validate(unittest.TestCase):
    def test_android(self): self.assertEqual(normalize_id(" com.example.App "),("com.example.App",None))
    def test_numeric(self): self.assertEqual(normalize_id("1234567890"),("1234567890",None))
    def test_scientific(self): self.assertEqual(normalize_id("1.2345E+09")[1],"scientific_notation_id")
    def test_rounded(self): self.assertEqual(normalize_id("1234000000")[1],"possible_rounded_numeric_id")
    def test_injection(self): self.assertIsNotNone(normalize_id("https://bad.com")[1])
    def test_parser(self): self.assertEqual(parse_ids("Name,Bundle ID\nA,1234567890\nB,com.example.app\nC,1234567890"),["1234567890","com.example.app","1234567890"])
    def test_line_parse(self): self.assertEqual(parse_ids("com.example.app\n\n1234567890"),["com.example.app","","1234567890"])
    def test_file_formula(self): self.assertIn(b"'=HYPERLINK",csv_bytes(Batch(["=HYPERLINK()"]).rows()))

class Metrics(unittest.TestCase):
    def test_basic(self):
        result=summarize_history("com.example.app",rows("US",[20,20,20,20])+rows("IN",[40,40,40,40]),TODAY)
        self.assertEqual((result["top_country"],result["estimated_installs"],result["share_of_comparable_tracked_country_installs_pct"],result["status"]),("IN",160,66.67,"estimated"))
    def test_latest_partial_excluded(self):
        r=summarize_history("com.example.app",rows("IN",[3,3,3,3])+rows("US",[2,2,2,2])+rows("US",[5000],dt.date(2026,12,20)),TODAY)
        self.assertEqual(r["top_country"],"IN")
    def test_stale(self):
        r=summarize_history("1234567890",rows("US",[10,10,10,10],dt.date(2026,11,1)),TODAY)
        self.assertEqual(r["reason"],"stale_history")
    def test_missing(self):
        r=summarize_history("1234567890",rows("IN",[10,10,10,10])+rows("US",[2,2,2,2])+rows("JP",[999]),TODAY)
        self.assertEqual((r["top_country"],r["status"],r["missing_countries"]),("IN","partial",1))
    def test_conflicting_duplicate(self):
        r=summarize_history("1234567890",rows("US",[25,20,20,20])+rows("US",[15])+rows("IN",[10,10,10,10]),TODAY)
        self.assertEqual((r["top_country"],r["status"],r["comparable_countries"]),("IN","limited",1))
        self.assertEqual(r["share_of_comparable_tracked_country_installs_pct"],"")
    def test_tie(self):
        r=summarize_history("1234567890",rows("US",[10]*4)+rows("IN",[10]*4),TODAY)
        self.assertEqual((r["top_country"],r["status"]),("","tie"))
    def test_no_data(self): self.assertEqual(summarize_history("1234567890",[],TODAY)["status"],"unavailable")
    def test_missing_numeric(self):
        r=summarize_history("1234567890",rows("US",[None,-5,float("nan"),True]),TODAY)
        self.assertEqual(r["reason"],"no_country_with_four_comparable_weeks")
    def test_distinct_windows(self):
        r=summarize_history("1234567890",rows("US",[10]*4)+rows("IN",[10]*4,start=START-dt.timedelta(days=7)),TODAY)
        self.assertEqual((r["top_country"],r["missing_countries"]),("US",1))
    def test_same_duplicate_does_not_double_count(self):
        r=summarize_history("1234567890",rows("US",[10]*4)+rows("US",[10]*4)+rows("IN",[20]*4),TODAY)
        self.assertEqual(r["share_of_comparable_tracked_country_installs_pct"],66.67)

class MockResponse(io.BytesIO):
    def __init__(self,data,headers=None): super().__init__(json.dumps(data).encode()); self.headers=headers or {}
class MockOpener:
    def __init__(self,responses): self.responses=iter(responses);self.requests=[]
    def open(self,request,timeout):
        self.requests.append(request)
        obj=next(self.responses)
        if isinstance(obj,Exception): raise obj
        return obj

class BatchTest(unittest.TestCase):
    def test_dedup_order(self):
        op=MockOpener([MockResponse([]),MockResponse([])])
        a=GeoAPI("unit-fake-token",opener=op,sleep=lambda x:None)
        b=Batch(["com.a.app","1234567890","com.a.app","1.234E+09"])
        b.run(a,1); b.run(a,25)
        self.assertEqual(a.calls,2)
        self.assertEqual([r["bundle_id"] for r in b.rows()],b.ids)
        self.assertEqual([r["status"] for r in b.rows()],["unavailable","unavailable","unavailable","invalid"])
        self.assertTrue(op.requests[0].full_url.endswith("/country-metrics-history"))
    def test_halts_auth_and_retains_pending(self):
        op=MockOpener([urllib.error.HTTPError("https://appgoblin.info",401,"secret",{},None)])
        b=Batch(["com.a.app","com.b.app"]);a=GeoAPI("unit-fake-token",opener=op)
        b.run(a,2)
        self.assertEqual(a.calls,1)
        self.assertNotIn("secret",b.halted)
        self.assertEqual(b.pending(),["com.b.app"])
    def test_stop_codes(self):
        for code in [402,403,429]:
            with self.subTest(code=code):
                op=MockOpener([urllib.error.HTTPError("https://appgoblin.info",code,"private",{},None)])
                with self.assertRaisesRegex(StopBatch,f"HTTP {code}"):
                    GeoAPI("unit-fake-token",opener=op).fetch("com.a.app")
    def test_timeout(self):
        op=MockOpener([TimeoutError("private")])
        with self.assertRaisesRegex(StopBatch,"timeout"):
            GeoAPI("unit-fake-token",opener=op).fetch("com.a.app")
    def test_quota(self):
        op=MockOpener([MockResponse([],{"X-RateLimit-Daily-Remaining":"0"})])
        a=GeoAPI("unit-fake-token",opener=op)
        a.fetch("com.a.app")
        with self.assertRaises(StopBatch):a.fetch("com.b.app")
        self.assertEqual(a.calls,1)
    def test_pacing(self):
        sleeps=[];op=MockOpener([MockResponse([]),MockResponse([])])
        a=GeoAPI("unit-fake-token",opener=op,clock=lambda:10,sleep=sleeps.append)
        a.fetch("com.a.app");a.fetch("com.b.app")
        self.assertEqual(sleeps,[2.5])

if __name__=="__main__": unittest.main()
