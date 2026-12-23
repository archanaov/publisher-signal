import unittest
from unittest.mock import patch
from pitch import ranked_suggest,banner_floor_case
from signal_engine import Desk,descriptive_case_aliases,paired_descriptive_case,store_signals
from test_pitch_selection import trend

class Interim(unittest.TestCase):
    def test_descriptive_e2e(self):
        url="https://verve.com/case-studies/example-utility/"
        store="https://play.google.com/store/apps/details?id=demo.alarm"
        title="ExampleStudio's Sample alarm clocks record ad revenue growth"
        body="ExampleStudio's Sample app was an alarm clock utility. The publisher tested different floor prices on existing banners, adjusted them, and improved advertising yield and eCPM. The app supports alarm dismissal and wake-up tasks. Ad revenue increased after the tests."
        def row(u,t,b):return {"url":u,"title":t,"excerpts":[b]}
        class Client:
            def search(self,objective,queries):
                if "exact official Google Play" in objective:
                    return {"results":[row(store,"Sample - Alarm Clock - Apps on Google Play","[Sleep Tracker & Alarm Clock by ExampleStudio](https://play.google.com/store/apps/dev?id=22)\nContains ads\nIn-app purchases. Alarm clock and wake-up tasks.")]}
                return {"results":[row(url,title,body)]}
            def fetch_articles(self,urls,objective):
                return {"results":[row(url,title,body)] if url in urls else []}
        ag={"source":"https://appgoblin.info/apps/demo.alarm","summaries":{"weekly_global_estimates":{"weeks":trend()},"summary":{"metrics":{"Estimated monthly active users":100000,"Estimated monthly ad revenue (USD)":6000}}}}
        with patch("signal_engine.signals",return_value=ag):
            out=Desk(lambda:Client()).research("demo.alarm",deep=True)
        r=out["recommendation"]
        self.assertEqual(r["source"],url)
        self.assertEqual(r["angle"],"Historical banner floor testing")
        self.assertIn("floor prices",r["linkedin_opener"])
        self.assertIn("wake-up tasks",r["linkedin_opener"])
        self.assertIn(ag["source"],r["sources"])
        self.assertIn("modeled",r["why"])
        for key in ("opener","linkedin_opener"):
            self.assertNotIn("AppGoblin",r[key])
            self.assertNotIn("%",r[key])
    def test_reject_wrong_scope(self):
        a=descriptive_case_aliases("Sample - Alarm Clock","Sleep Tracker by ExampleStudio")
        self.assertTrue(paired_descriptive_case(a,"ExampleStudio Sample alarm clock","ExampleStudio Sample app offers an alarm clock."))
        for title,body in [
            ("Sample alarm clock", "ExampleStudio Sample app offers an alarm clock."),
            ("ExampleStudio Sample 2", "ExampleStudio Sample app offers an alarm clock."),
            ("ExampleStudio Sample", "ExampleStudio Sample app is a finance dashboard."),
            ("ExampleStudio Sample", "OtherStudio Sample app is an alarm clock.")
        ]:self.assertFalse(paired_descriptive_case(a,title,body))
    def test_no_future_or_preview(self):
        i={"app":"Sample Alarm","source":"https://example.org/store","ads_disclosed":True,**store_signals("Alarm clock and wake-up tasks.")}
        c={"scope":"Sample Alarm","source":"https://example.org/case","exact_app":True,"monetization":True,"read_mode":"article extract"}
        for body in ["The app never tested floor prices on banner ads for ad yield.","It plans to test floor prices on banner ads for eCPM.","The app tested floor prices for video ads, revenue improved."]:
            self.assertIsNone(banner_floor_case(dict(c,_text=body),i))
        self.assertIsNone(banner_floor_case(dict(c,read_mode="search preview",_text="The app tested floor prices on banner ads, improving eCPM."),i))
    def test_model_only_is_question(self):
        i={"app":"Sample","source":"https://example.org/store","ads_disclosed":True}
        ag={"source":"https://appgoblin.info/apps/sample","summaries":{"weekly_global_estimates":{"weeks":trend()}}}
        r=ranked_suggest(i,[],ag)
        for key in ("opener","linkedin_opener"):
            self.assertNotIn("AppGoblin",r[key])
            self.assertIn("keeping pace",r[key])
            self.assertNotIn("%",r[key].split("TapMind")[0])
