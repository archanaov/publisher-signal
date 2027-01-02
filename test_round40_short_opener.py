"""Localized display aliases never alter exact app or historical scope."""
import os
import unittest
from unittest.mock import patch
from pitch import outreach_app_name,ranked_suggest
from test_round39_localized_discovery import replay,PKG

class ShortOpeners(unittest.TestCase):
    def test_alias_source_guard(self):
        r=replay()
        i=r["identity"]
        self.assertEqual(outreach_app_name(i),"Nico Nico Douga")
        self.assertEqual(outreach_app_name(dict(i,store_legal_source="https://example.org")),"ニコニコ動画")
        self.assertEqual(outreach_app_name(dict(i,store_self_name="https://nicovideo.jp")),"ニコニコ動画")
        self.assertEqual(outreach_app_name(dict(i,app="ファンタジーゲーム-王国の冒険シーズン2")),"ファンタジーゲーム-王国の冒険シーズン2")
        title="Puzzle Master - Episode 2"
        self.assertEqual(outreach_app_name({"app":title}),title)
        self.assertEqual(outreach_app_name({"app":"Example Audio: Music"}),"Example Audio")
        self.assertEqual(outreach_app_name({"app":"Merge Mansion: Puzzles & Story"}),"Merge Mansion")
        self.assertEqual(i["store_id"],PKG)

    def test_publisher_level_case_keeps_scope(self):
        r=replay()
        rec=r["recommendation"];msg=rec["linkedin_opener"]
        self.assertFalse(rec["case_exact_app"])
        self.assertLessEqual(len(msg),300)
        for valid in ("earlier","brand demand","ad-operations efficiency","if compatible","ad-free members","ad ops workload","programmatic"):
            self.assertIn(valid,msg)
        self.assertNotIn("27%",msg)
        self.assertNotIn("Nico Nico Douga's earlier",msg)

    def test_localized_fallback_product_route(self):
        i=replay()["identity"]
        i={k:v for k,v in i.items() if k not in ("store_self_name","store_legal_source","store_legal_owner")}
        i.update(product_features={"video_entertainment":True},iap_disclosed=False)
        rec=ranked_suggest(i,[])
        self.assertEqual(rec["angle"],"Video entertainment: protect viewing")
        msg=rec["linkedin_opener"]
        self.assertLessEqual(len(msg),300)
        self.assertIn("ニコニコ動画",msg)
        self.assertNotIn("見放題",msg)
        self.assertIn("if available",msg)
        self.assertIn("without increasing interruptions",msg)
        self.assertIn("programmatic",msg)

    def test_distinct_franchise_titles_and_runner_mechanic(self):
        from signal_engine import store_signals
        for title in ("CookieRun: OvenBreak","CookieRun: Kingdom"):
            self.assertEqual(outreach_app_name({"app":title}),title)
        raw="## About this game\nA cookie endless runner! Jump and slide, collect jellies, race your friends, and enjoy racing missions and different tracks."
        result=store_signals(raw)
        features=result["product_features"]
        self.assertTrue(features["runner_game"])
        self.assertFalse(features["vehicle_racing"])
        self.assertFalse(features["driving_missions"])
        i=dict(app="CookieRun: OvenBreak",publisher="Game Studio",source="https://play.google.com/store/apps/details?id=example.runner",ads_disclosed=True,iap_disclosed=False,product_features=features)
        rec=ranked_suggest(i,[])
        self.assertEqual(rec["angle"],"Runner games: protect run flow")
        self.assertIn("between runs",rec["linkedin_opener"])
        self.assertIn("CookieRun: OvenBreak",rec["linkedin_opener"])
        self.assertNotIn("driving",rec["linkedin_opener"])
        vehicle=store_signals("## About this game\nDrive cars through racing tracks and complete missions in an open world.")["product_features"]
        self.assertTrue(vehicle["vehicle_racing"])
        self.assertTrue(vehicle["driving_missions"])
        self.assertFalse(vehicle["runner_game"])
    def test_actual_mocked_ui(self):
        from streamlit.testing.v1 import AppTest
        from qa_budget import PublicBudget
        r=replay()
        with patch.dict(os.environ,{"PUBLISHER_SIGNAL_PUBLIC_QA":"1"}),patch("signal_engine.Desk.research",return_value=r),patch("qa_budget.PUBLIC_BUDGET",PublicBudget(gap=0)):
            at=AppTest.from_file("streamlit_app.py").run(timeout=30)
            next(w for w in at.text_input if w.label.startswith("Android package")).set_value(PKG)
            next(w for w in at.button if w.label=="Research").click().run(timeout=30)
            self.assertFalse(at.exception)
            msg=next(w for w in at.text_area if w.label=="LinkedIn opener (draft only)").value
            self.assertLessEqual(len(msg),300)
            self.assertIn("earlier work on premium brand demand",msg)
            self.assertIn("ad-free members",msg)
