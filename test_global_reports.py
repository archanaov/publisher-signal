import unittest
from datetime import date
from business_reports import report_row,report_period
from signal_engine import store_signals,Desk
from unittest.mock import patch
from pitch import ranked_suggest

D=date(2026,12,22)
URL="https://www1.hkexnews.hk/listedco/listconews/sehk/2026/0819/report.pdf"
BASE={"url":URL,"title":"Interim Results Announcement for the Six Months Ended 30 June 2026","date":"2026-08-19","read_mode":"article extract"}
P="Example Game Studios"
APP="Mystery Quest: Anime MMORPG"
class GlobalTests(unittest.TestCase):
    def test_h1_hkex_exact_game_lifecycle(self):
        body=f"{P} Inc. interim report. Mystery Quest (localized title), launched in 2019, has maintained robust long-term operational performance. Continued updates support the game's stability. Advertising expenses rose due to marketing of another game."
        evidence=report_row(dict(BASE,_text=body),P,app_name=APP,verified=True,today=D)
        self.assertEqual(evidence["period"],"H1 2026")
        self.assertEqual(evidence["business_signal"],"mature_game_lifecycle")
        self.assertTrue(evidence["exact_app"])
        identity={"app":APP,"publisher":P,"ads_disclosed":True,"iap_disclosed":True,"source":"https://play.google.com/store/apps/details?id=example.quest",
                  "product_features":{"immersive_game":True}}
        report={"source":"https://appgoblin.info/apps/example.quest","summaries":{"sdk_scan":{"detections":{"mediation":["admob.com"]}}}}
        out=ranked_suggest(identity,[evidence],report)
        self.assertIn("long-running",out["opener"])
        self.assertNotIn("AdMob",out["opener"])
        self.assertIn("not a reported increase in ad revenue",out["why"])
    def test_sequel_not_original(self):
        body=f"{P} Inc. interim report. Mystery Quest: Sequel has maintained robust long-term operational performance. Marketing expenses increased."
        self.assertIsNone(report_row(dict(BASE,_text=body),P,app_name=APP,verified=True,today=D))
    def test_sequel_ip_reference_next_sentence_not_original(self):
        text=f"{P} Inc. interim report. Mystery Quest: Sequel is adapted from Mystery Quest (original IP) novels. The game has maintained stable long-term operations."
        self.assertIsNone(report_row(dict(BASE,_text=text),P,app_name=APP,verified=True,today=D))
    def test_immersive_game_beats_tech(self):
        idn={"app":APP,"source":"https://play.google.com/store/apps/details?id=example.quest","ads_disclosed":True,"iap_disclosed":True}
        idn.update(store_signals("Contains ads In-app purchases. A sweeping open-world anime MMORPG with new modes."))
        report={"source":"https://appgoblin.info/apps/example.quest","summaries":{"sdk_scan":{"detections":{"mediation":["admob.com"]}}}}
        out=ranked_suggest(idn,[],report)
        self.assertIn("free players",out["opener"])
        self.assertNotIn("AdMob",out["opener"])
    @patch("signal_engine.signals",return_value=None)
    def test_dedicated_interim_lane_not_mixed_in_with_ad_search(self,_):
        st="https://play.google.com/store/apps/details?id=example.quest"
        body=f"{P} Inc. interim report. Mystery Quest (localized title), launched in 2019, has maintained robust long-term operational performance. Continued updates support the game's stability."
        def r(url,title,body):
            return {"url":url,"title":title,"excerpts":[body],"publish_date":"2026-08-19"}
        class Client:
            def search(self,objective,queries):
                if "exact official Google Play" in objective:
                    return {"results":[r(st,"Mystery Quest: Anime MMORPG - Apps on Google Play",f"[{P}](https://play.google.com/store/apps/dev?id=1) Contains ads In-app purchases. An open-world MMORPG.")]}
                if "latest interim results" in objective:
                    return {"results":[r(URL,BASE["title"],body)]}
                return {"results":[]}
            def fetch_articles(self,urls,objective):
                return {"results":[r(URL,BASE["title"],body)]}
        x=Desk(Client).research("example.quest")
        self.assertEqual(x["recommendation"]["source"],URL)
        self.assertIn("H1 2026",x["pitch"])
        self.assertLessEqual(x["searches"],8)
    def test_cover_only_report_lead_read_before_rejection(self):
        body=f"{P} Inc. The board announces interim results for the six months ended 30 June 2026."
        row=dict(BASE,_text=body)
        self.assertTrue(report_row(row,P,app_name=APP,verified=False,today=D)["context_only"])
        self.assertIsNone(report_row(row,P,app_name=APP,verified=True,today=D))
    def test_hkex_unrelated_issuer_rejected(self):
        body="Other Game Company. Mystery Quest (localized title) has maintained robust long-term operational performance."
        self.assertIsNone(report_row(dict(BASE,_text=body),P,app_name=APP,verified=True,today=D))
