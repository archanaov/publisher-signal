import unittest
from unittest.mock import patch
import scout_shared as shared
from test_scout_shared import Fixture
from test_scout_auto import card,app_brief
import scout_auto as auto

class DailyRunner(unittest.TestCase):
    def setUp(self):
        self.f=Fixture()
        self.rpc=shared.RPC("https://abcdefghijklmnopqrst.supabase.co","fixture-key",self.f.transport)
        self.cards=[card(1),card(2)]
        self.f.state["scout_state"]["cards"]=self.cards

    def test_scan_first_then_shared_daily_drafts(self):
        def research(ident):
            self.assertIn("scout_finish",self.f.calls)
            self.assertTrue(any(r["status"]=="reserved" and r["bundle"]==ident for r in self.f.state["scout_state"]["aux_attempts"][auto.STATE]["records"].values()))
            return app_brief(next(x for x in self.cards if x["bundle"]==ident))
        with patch("gtm_scout_feed.daily",return_value={"checked":["fixture"],"errors":{},"deferred":[]}),patch("scout_auto.free_ready",return_value=True),patch("scout_auto.default_research",side_effect=research) as r:
            first=shared.daily_worker(self.rpc,qualify=True)
            second=shared.daily_worker(self.rpc,qualify=True)
        self.assertEqual(first["status"],"completed")
        self.assertEqual(first["research"]["finished"],2)
        self.assertEqual(second["research"]["finished"],0)
        self.assertEqual(r.call_count,2)

    def test_partial_scan_never_researches(self):
        with patch("scout_shared.run",return_value={"status":"partial"}),patch("scout_auto.execute") as e:
            r=shared.daily_worker(self.rpc,qualify=True)
            self.assertEqual(r["research"]["status"],"scan_incomplete")
            e.assert_not_called()

    def test_scan_only_and_missing_free_config(self):
        with patch("gtm_scout_feed.daily",return_value={"checked":["fixture"],"errors":{},"deferred":[]}),patch("scout_auto.free_ready",return_value=False),patch("scout_auto.execute") as e:
            self.assertEqual(shared.daily_worker(self.rpc)["research"]["status"],"not_requested")
            self.assertEqual(shared.daily_worker(self.rpc,qualify=True)["research"]["status"],"free_configuration_unavailable")
            e.assert_not_called()
        self.assertNotIn("aux_attempts",self.f.state["scout_state"])

    def test_reservation_failure_does_not_repeat_scan(self):
        with patch("scout_shared.run",return_value={"status":"completed"}) as s,patch("scout_auto.free_ready",return_value=True),patch("scout_auto.execute",side_effect=shared.SharedUnavailable("secret must not appear in output")):
            r=shared.daily_worker(self.rpc,qualify=True)
            self.assertEqual(r,{"status":"completed","research":{"finished":0,"status":"stopped_safely"}})
            s.assert_called_once()
