import unittest
from datetime import date
from unittest.mock import patch
from signal_engine import Desk,select_article_urls,store_signals
from business_reports import issuer_aliases,report_queries,report_row
from pitch import ranked_suggest

D=date(2026,12,22)
P="Example Media Inc. Group"
STORE="https://play.google.com/store/apps/details?id=demo.news"
REPORT="https://www.sec.gov/Archives/edgar/data/1234/5678/report.htm"
TITLE="Example Media Incorporated Reports Q3 2026"
BODY="Example Media Inc. reported quarterly financial results. Advertising revenue decreased due to declines in premium programmatic volume. This result is for our business overall; not a specific application or individual ad placement."
ROW={"url":REPORT,"title":TITLE,"_text":BODY,"date":"2026-11-01","read_mode":"article extract"}

class BusinessTests(unittest.TestCase):
    def test_issuer_report_headline_is_not_a_business_segment(self):
        row=dict(ROW,title="Example Media Reports Third Quarter 2026 Results",_text="# Example Media Reports Third Quarter 2026 Results\nExample Media Inc. reported third quarter 2026 financial results. Advertising revenue increased year over year. The company described strong operations across the group with additional advertiser demand.")
        out=report_row(row,P,verified=True,today=D,app_name="Example Media")
        self.assertIsNotNone(out)
        self.assertIsNone(out.get("signal_segment"))
    def test_learning_content_is_not_editorial_news(self):
        self.assertFalse(store_signals("Practice speaking English with articles, video lessons and daily exercises.")["product_features"]["editorial_video"])
        self.assertTrue(store_signals("Breaking celebrity news and exclusive video coverage from our newsroom.")["product_features"]["editorial_video"])
    def test_issuer_aliases(self):
        self.assertIn("example media incorporated",issuer_aliases(P))
        self.assertIn("example media inc",issuer_aliases(P))
    def test_reports_are_dynamic_and_distinct(self):
        q=report_queries(P,"Example News",D)
        self.assertTrue(any("2026" in a and "site:sec.gov" in a for a in q))
        self.assertTrue(any("Example News" in a for a in q))
    def test_report_valid_and_company_scope(self):
        r=report_row(ROW,P,verified=True,today=D)
        self.assertEqual(r["business_signal"],"programmatic_pressure")
        self.assertFalse(r["exact_app"])
        self.assertFalse(r["monetization"])
        app={"app":"Example News","publisher":P,"ads_disclosed":True,"source":STORE,"product_features":{"daily_games":True,"membership":True}}
        o=ranked_suggest(app,[r])
        self.assertIn("Q3 2026",o["opener"])
        self.assertIn("daily games",o["opener"])
        self.assertIn("company level",o["why"])
        self.assertNotIn("AdMob",o["opener"])
    def test_sec_exhibit_filename_replaced_with_report_body_period(self):
        r=dict(ROW,title="Ex 991Q32026Example Pressrele",_text="Example Media Inc. released Q3 2026 earnings results. "+BODY)
        self.assertEqual(report_row(r,P,verified=True,today=D)["period"],"Q3 2026")
    def test_fetched_body_must_name_issuer(self):
        self.assertIsNone(report_row(dict(ROW,_text=BODY.replace("Example Media Inc.","Other Inc.")),P,verified=True,today=D))
    def test_stale_mismatched_or_unofficial_report_rejected(self):
        for r in [dict(ROW,title=TITLE.replace("2026","2023")),
                  dict(ROW,title="Other Inc. Q3 2026 Results",_text=BODY.replace("Example Media Inc.","Other Inc.")),
                  dict(ROW,url="https://randomblog.com/earnings/report")]:
            self.assertIsNone(report_row(r,P,verified=True,today=D))
    def test_snippet_not_promoted(self):
        r=report_row(ROW,P,verified=False,today=D)
        self.assertTrue(r["context_only"])
        self.assertIsNone(r["business_signal"])
        o=ranked_suggest({"app":"Example News","ads_disclosed":True,"source":STORE},[r])
        self.assertNotIn("Q3 2026",o["opener"])
    def test_group_report_without_ads_does_not_assume_app_ads(self):
        r=report_row(ROW,P,verified=True,today=D)
        o=ranked_suggest({"app":"Example News","ads_disclosed":False,"source":STORE},[r])
        self.assertEqual(o["level"],"qualification")
    @patch("signal_engine.signals",return_value=None)
    def test_end_to_end_report_discovery_and_read_budget(self, _):
        def row(url,title,body):return {"url":url,"title":title,"excerpts":[body]}
        class Client:
            def search(self,objective,queries):
                if "exact official Google Play" in objective:
                    return {"results":[row(STORE,"Example News - Apps on Google Play",
                        f"[{P}](https://play.google.com/store/apps/dev?id=22)\nContains ads\nDaily puzzles and VIP membership.")]}
                if "quarterly earnings" in objective:
                    return {"results":[row(REPORT,TITLE,BODY)]}
                return {"results":[]}
            def fetch_articles(self,urls,objective):
                self.urls=urls
                return {"results":[row(REPORT,TITLE,BODY)]}
        client=Client()
        out=Desk(lambda:client).research("demo.news")
        self.assertEqual(out["recommendation"]["source"],REPORT)
        self.assertEqual(out["article_check"]["matched"],1)
        self.assertLessEqual(out["searches"],5)
        self.assertNotIn("_text",str(out))

    def test_sequential_recovery_with_yoy_decline(self):
        row=dict(ROW,_text="Example Media Inc. Q3 2026 results. Advertising revenue declined 10% year-over-year. Advertising revenue increased 23% compared with Q2. The publisher is modernizing its auction technology and reports these company level financial results.")
        r=report_row(row,P,verified=True,today=D)
        self.assertEqual(r["business_signal"],"advertising_growth")
        self.assertEqual(r["reported_change"]["basis"],"quarter-over-quarter")
        o=ranked_suggest({"app":"Example News","publisher":P,"source":STORE,"ads_disclosed":True},[r])
        self.assertIn("23% quarter-over-quarter increase",o["linkedin_opener"])
        self.assertNotIn("23% year-over-year",o["opener"])
