import unittest
from pitch import documented_paid_inventory, ranked_suggest

class GenericHistoricalInventory(unittest.TestCase):
    def setUp(self):
        self.identity={"app":"Example App","publisher":"Example Company","source":"https://example.org/store","ads_disclosed":True,"iap_disclosed":True}
        self.case={"scope":"Example App","source":"https://example.org/case","exact_app":True,"date":"2026-08-01","monetization":True,"acquisition":False,"read_mode":"article extract"}
    def test_formats(self):
        scenarios=[
            ("Rewarded video ads were introduced. Ad revenue improved.", "rewarded video"),
            ("The publisher launched banner ad units. Ad earnings increased.", "banner"),
            ("The team deployed interstitial ads to grow ad yield.", "interstitial"),
            ("The app served native ad placements. Ad revenue increased.", "native"),
            ("The app implemented mid-roll video ads. Ad earnings grew.", "in-stream video"),
            ("The developer introduced app-open inventory. Ad performance improved.", "app-open"),
        ]
        for body,fmt in scenarios:
            with self.subTest(body=body):
                self.assertEqual(documented_paid_inventory(body),fmt)
                out=ranked_suggest(self.identity,[dict(self.case,_text=body)])
                self.assertEqual(out["angle"], "Historical documented "+fmt+" advertising")
                self.assertIn(fmt,out["linkedin_opener"])
                self.assertIn("TapMind",out["linkedin_opener"])
                self.assertIn("still active",out["linkedin_opener"])
                self.assertIn("purchase conversion",out["linkedin_opener"])
                self.assertNotIn("AppGoblin",out["linkedin_opener"])
    def test_unverified(self):
        for body in [
            "The developer plans to integrate rewarded video ads. Ad revenue improved.",
            "The team never implemented banner ads. Ad performance improved.",
            "The partner explains how another app integrated native ads. Ad revenue grew.",
            "The developer added rewarded video ads to improve engagement.",
            "The app had rewarded video ads. Ad revenue grew.",
        ]:
            self.assertIsNone(documented_paid_inventory(body))
    def test_scope_and_preview(self):
        body="Rewarded video ads were introduced. Ad revenue improved."
        for case in [dict(self.case,exact_app=False),dict(self.case,read_mode="search preview")]:
            out=ranked_suggest(self.identity,[dict(case,_text=body)])
            self.assertNotEqual(out["angle"],"Historical documented rewarded video advertising")
    def test_guard(self):
        identity=dict(self.identity,product_features={"transport_live_status":True})
        out=ranked_suggest(identity,[dict(self.case,_text="The publisher launched banner ad units. Ad earnings increased.")])
        self.assertIn("without delaying live status",out["linkedin_opener"])
    def test_actual_value_exchange(self):
        body="The publisher implemented rewarded video ads in Example App to offer a free life in exchange for watching an ad. Ad revenue grew."
        out=ranked_suggest(self.identity,[dict(self.case,_text=body)])
        self.assertEqual(out["angle"],"Historical reward value exchange")
        self.assertIn("free life",out["linkedin_opener"])
        self.assertNotIn("brand trust",out["linkedin_opener"])
        self.assertIn("Rewarded",out["selected_usp"]["key"])
        self.assertIn("completion rate",out["decision"]["validation"])
        self.assertIn("Read exact-app",out["decision"]["evidence_strength"])
    def test_actual_natural_gameplay_break(self):
        body="After reviewing user behavior, Example App identified natural pauses in the game which they filled with new rewarded video ad units. Ad revenue grew."
        out=ranked_suggest(self.identity,[dict(self.case,_text=body)])
        self.assertEqual(out["angle"],"Historical rewarded natural-break strategy")
        self.assertIn("natural breaks",out["linkedin_opener"])
    def test_competitive_fallback(self):
        from signal_engine import store_signals
        i=dict(self.identity,**store_signals("Battle against opponents in tournaments and climb the multiplayer leaderboard."))
        out=ranked_suggest(i,[])
        self.assertEqual(out["angle"],"Competitive games: protect match flow")
        self.assertIn("between matches",out["linkedin_opener"])
        self.assertIn("if available",out["linkedin_opener"])
