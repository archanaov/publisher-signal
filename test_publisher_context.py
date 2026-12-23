import unittest
from datetime import date
from unittest.mock import patch
from publisher_context import ownership_candidate,news_row
from business_reports import report_period,report_row
from signal_engine import Desk,Search
from pitch import ranked_suggest,case_hook
D=date(2026,12,22)
CHILD="Example Audio AB"
PARENT="Example Audio Holdings S.A."
OWN="https://www.sec.gov/Archives/edgar/data/12345/56789/subs.htm"
REPORT="https://www.sec.gov/Archives/edgar/data/12345/99999/earnings.htm"
STORE="https://play.google.com/store/apps/details?id=demo.audio"
BODY=f"The following is a list of subsidiaries of {PARENT} as of December 31, 2025:\n| Name | Jurisdiction |\n| {CHILD} | Sweden |"
REPBODY=f"{PARENT} announced Q3 2026 results. Ad-supported revenue grew 9% year over year. Revenue from the ad-supported business is a group-wide measure and does not establish app-specific performance."
def r(url,title,text,date="2026-11-02"):
    return {"url":url,"title":title,"_text":text,"date":date,"read_mode":"article extract"}
class Tests(unittest.TestCase):
    def test_ownership_exact_recent(self):
        x=ownership_candidate(r(OWN,"Subsidiaries",BODY),CHILD,today=D)
        self.assertEqual(x["name"],PARENT.rstrip("."))
        self.assertTrue(x["verified"])
        self.assertIsNone(ownership_candidate(r(OWN,"Subsidiaries",BODY.replace(CHILD,"Other Audio AB")),CHILD,today=D))
        self.assertIsNone(ownership_candidate(r("https://randomblog.com/subsidiaries","Subsidiaries",BODY),CHILD,today=D))
        self.assertIsNone(ownership_candidate(r(OWN,"Subsidiaries",BODY.replace("2025","2020")),CHILD,today=D))
    def test_fiscal_periods(self):
        self.assertEqual(report_period(r(REPORT,"Q3FY26 Shareholder Letter",REPBODY),D)[0],"Q3 2026")
        self.assertEqual(report_period(r(REPORT,"Third Quarter 2026 Results",REPBODY),D)[0],"Q3 2026")
        self.assertEqual(report_period(r(REPORT,"document-20260930x6xk",REPBODY),D)[0],"Q3 2026")
    def test_comparative_table_not_prior_year(self):
        text="Q3 2025 | Q3 2026 | YoY comparison. Q4 2026 forecast."
        self.assertEqual(report_period(r(REPORT,"sec.gov",text,"2026-10-22"),D)[0],"Q3 2026")
    def test_ad_supported_growth_report(self):
        x=report_row(r(REPORT,"Q3 2026 Earnings",REPBODY),PARENT,verified=True,today=D)
        self.assertEqual(x["business_signal"],"advertising_growth")
    def test_report_scope_from_regulator_identifier(self):
        row=r(REPORT,"Q3 2026 Earnings","Ad-supported revenue grew 9% year over year in the third quarter. The document reports the group's ad business and consolidated result for the period in detail.")
        self.assertIsNone(report_row(row,PARENT,verified=True,today=D))
        self.assertEqual(report_row(row,PARENT,verified=True,today=D,expected_cik="12345")["business_signal"],"advertising_growth")
        self.assertIsNone(report_row(row,PARENT,verified=True,today=D,expected_cik="99999"))
    def test_year_to_date_growth_not_quarter_growth(self):
        text=f"{PARENT} Q3 2026 Results. The decrease in the nine months ended September 30, 2026 was driven by lower purchases, partially offset by higher advertising revenue."
        x=report_row(r(REPORT,"Q3 2026 Earnings",text),PARENT,verified=True,today=D)
        self.assertEqual(x["signal_window"],"year-to-date")
    def test_conflicting_segments_never_pick_wrong_brand(self):
        text=f"{PARENT} Q3 2026 Results.\n## Other Audio\nAdvertising revenue decreased and listening hours were lower.\n## Example Audio and Off-platform\nAdvertising revenue grew and engagement improved."
        x=report_row(r(REPORT,"Q3 2026 Earnings",text),PARENT,verified=True,today=D,app_name="Example Audio: Music")
        self.assertEqual(x["signal_segment"],"Example Audio and Off-platform")
        self.assertEqual(x["business_signal"],"advertising_growth")
        self.assertFalse(x["exact_app"])
        self.assertIsNone(report_row(r(REPORT,"Q3 2026 Earnings",text),PARENT,verified=True,today=D,app_name="Unrelated App"))
    def test_news_verified_not_generic(self):
        url="https://adexchanger.com/publishers/example-audio"
        b="Example Audio announced the launch of an ad-supported tier in several countries. The company described its commercial strategy and rollout for the new tier."
        x=news_row(r(url,"Example Audio launches ad-supported tier",b),"Example Audio","Example Audio",verified=True,today=D)
        self.assertEqual(x["news_signal"],"ad_supported_launch")
        self.assertIsNone(news_row(r(url,"Other Startup funding round",b),"Example Audio","Example Audio",verified=True,today=D))
        y=news_row(r(url,"Example Audio launches ad-supported tier",b),"Example Audio","Example Audio",verified=False,today=D)
        self.assertTrue(y["context_only"])
    @patch("signal_engine.signals",return_value=None)
    def test_adaptive_parent_report_discovery(self,_):
        def row(url,title,body):
            return {"url":url,"title":title,"excerpts":[body],"publish_date":"2026-11-02"}
        class Client:
            def search(self,objective,queries):
                if "exact official Google Play" in objective:
                    return {"results":[row(STORE,"Example Audio - Apps on Google Play",
                         f"[{CHILD}](https://play.google.com/store/apps/dev?id=1)\nContains ads")]}
                if "authoritative parent-company" in objective:
                    return {"results":[row(OWN,"List of subsidiaries",BODY)]}
                if "verified legal parent" in objective:
                    return {"results":[row(REPORT,"Example Audio Holdings S.A. Q3 2026 Earnings",REPBODY)]}
                return {"results":[]}
            def fetch_articles(self,urls,objective):
                return {"results":[row(OWN,"List of subsidiaries",BODY)] if OWN in urls else
                        [row(REPORT,"Example Audio Holdings S.A. Q3 2026 Earnings",REPBODY)] if REPORT in urls else []}
        x=Desk(Client).research("demo.audio")
        self.assertTrue(x["parent_company"]["verified"])
        self.assertEqual(x["recommendation"]["source"],REPORT)
        self.assertIn(OWN,x["recommendation"]["sources"])
        self.assertIn("parent company",x["pitch"])
        self.assertLessEqual(x["searches"],8)
    def test_no_unrelated_market_format_pair(self):
        x={"_text":"App used bidding to improve ad revenue and native ads. "+"Other unrelated content. "*30+" India navigation.",
           "scope":"Example Audio","monetization":True,"acquisition":False}
        self.assertNotEqual(case_hook(x)[0],"Regional yield")
    @patch.object(Search,"_paused_until",0.0)
    @patch.object(Search,"_paused_status",None)
    def test_circuit_breaker(self):
        from urllib.error import HTTPError
        s=Search()
        with patch("signal_engine.urlopen",side_effect=HTTPError("https://mcp.parallel.ai",429,"Rate limit",{},None)) as req:
            for _ in range(2):
                with self.assertRaises(RuntimeError):s.rpc("test",{})
            self.assertEqual(req.call_count,1)

class ProviderBlockTests(unittest.TestCase):
    @patch.object(Search,"_paused_until",0.0)
    @patch.object(Search,"_paused_status",None)
    def test_tool_level_rate_limit_halts_rpc(self):
        s=Search()
        self.assertIn("429",s.provider_failure("HTTP 429"))
        with patch("signal_engine.urlopen") as req:
            with self.assertRaisesRegex(RuntimeError,"rate limit"):
                s.rpc("test",{})
            req.assert_not_called()
    @patch.object(Search,"_paused_until",0.0)
    @patch.object(Search,"_paused_status",None)
    def test_payment_block_halts_without_network(self):
        s=Search()
        s.provider_failure("HTTP 402")
        with patch("signal_engine.urlopen") as req:
            with self.assertRaisesRegex(RuntimeError,"HTTP 402"):
                s.rpc("test",{})
            req.assert_not_called()


    @patch.object(Search,"_paused_until",0.0)
    @patch.object(Search,"_paused_status",None)
    def test_quota_block_shared_across_apps(self):
        from urllib.error import HTTPError
        with patch("signal_engine.urlopen",side_effect=HTTPError("https://mcp.parallel.ai",429,"Rate limit",{"Retry-After":"18000"},None)) as req:
            with self.assertRaises(RuntimeError):Search().rpc("test",{})
            other=Search()
            self.assertTrue(other.rate_limited)
            self.assertGreaterEqual(int(other.retry_after),17999)
            with self.assertRaises(RuntimeError):other.rpc("test",{})
            self.assertEqual(req.call_count,1)

class EarlyLegalParentTests(unittest.TestCase):
    @patch("signal_engine.signals",return_value=None)
    def test_parent_proof_survives_later_rate_limit(self,_):
        calls=[]
        def row(url,title,body):
            return {"url":url,"title":title,"excerpts":[body],"publish_date":"2026-11-02"}
        class Client:
            rate_limited=False
            def search(self,objective,queries):
                calls.append(objective)
                if "exact official Google Play" in objective:
                    return {"results":[row(STORE,"Example Audio - Apps on Google Play",f"[{CHILD}](https://play.google.com/store/apps/dev?id=1)\nContains ads")]}
                if "official parent-company evidence" in objective:
                    return {"results":[row(OWN,"List of subsidiaries",BODY)]}
                self.rate_limited=True
                raise RuntimeError("HTTP 429")
            def fetch_articles(self,urls,objective):
                return {"results":[row(OWN,"List of subsidiaries",BODY)] if OWN in urls else []}
        class Regulator:
            calls=1
            errors=[]
            def find(self,publisher,app,parent):
                assert parent and parent.get("verified") and parent["name"]==PARENT.rstrip(".")
                report=report_row(r(REPORT,"Q3 2026 Earnings",REPBODY),PARENT,verified=True,today=D)
                report["ownership_source"]=OWN
                return [report]
        x=Desk(Client,sec_factory=Regulator).research("demo.audio",deep=True)
        self.assertTrue(x["parent_company"]["verified"])
        self.assertEqual(x["recommendation"]["source"],REPORT)
        self.assertIn(OWN,x["recommendation"]["sources"])
        self.assertIn("official parent-company evidence",calls[1])
        self.assertEqual(len(calls),3)

class PlainSegmentHeading(unittest.TestCase):
    def test_sec_bold_paragraph_segment(self):
        text="Example Audio Holdings S.A. announced Q3 2026 results.\nThird Quarter 2026 Other Service Segment Highlights\nAdvertising revenue declined 5% year-over-year.\nThird Quarter 2026 Example Audio and Off-platform Segment Highlights\nExample Audio and Off-Platform Third Quarter Revenue\nAdvertising revenue grew 1% year-over-year, partially offset by softer streaming advertising.\n"
        x=report_row(r(REPORT,"Q3 2026 Earnings",text),PARENT,verified=True,today=D,expected_cik="12345",app_name="Example Audio: Music")
        self.assertEqual(x["signal_segment"],"Example Audio and Off-platform")
        self.assertEqual(x["reported_change"]["percent"],1)
        self.assertFalse(x["exact_app"])

    def test_specific_recent_segment_outranks_generic_free_tier(self):
        from datetime import datetime,timezone
        identity={"app":"Example Audio: Music","publisher":CHILD,"source":STORE,"ads_disclosed":True,"ad_free_premium_source":"https://example.com/premium"}
        row={"business_report":True,"business_signal":"advertising_growth","scope":PARENT,"period":"Q3 2026","signal_segment":"Example Audio and Off-platform","reported_change":{"percent":1,"direction":"increase","basis":"year-over-year"},"date":datetime.now(timezone.utc).date().isoformat(),"source":REPORT,"ownership_source":OWN,"read_mode":"page text","exact_app":False}
        x=ranked_suggest(identity,[row])
        self.assertEqual(x["angle"],"Publisher earnings context + app ad monetization")
        self.assertIn("free-tier",x["linkedin_opener"])
        self.assertIn("segment",x["linkedin_opener"])
