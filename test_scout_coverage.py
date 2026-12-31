import unittest
from unittest.mock import patch
import gtm_scout_core as core
import gtm_scout_feed as feed
import gtm_scout_tab as tab
import scout_appads
import scout_shared as shared
import scout_auto as auto
from test_scout_shared import Fixture
from test_scout_appads import registered
from test_scout_auto import card

class Coverage(unittest.TestCase):
    def test_counts_distinguish_transport_from_coverage(self):
        result={"checked":[],"errors":{"fixture":"DNS"},"aux":{"direct app-ads.txt":{"checked":[],"failed":["a"],"deferred":["b"]},"chart in":"not due"}}
        self.assertEqual(feed.coverage(result),{"status":"no_valid_reads","checked":0,"failed":2,"deferred":2})
        result["checked"]=["ok"];self.assertEqual(feed.coverage(result)["status"],"partial")
        self.assertEqual(feed.coverage({"aux":{"chart in":"baseline"}})["status"],"verified")
        self.assertEqual(feed.coverage({"aux":{"chart in":"not due"}})["status"],"no_due_sources")
    def test_unsuccessful_scan_does_not_create_research(self):
        f=Fixture();rpc=shared.RPC("https://abcdefghijklmnopqrst.supabase.co","fixture-key",f.transport)
        with patch("gtm_scout_feed.daily",return_value={"checked":[],"errors":{"fixture":"DNS"}}),patch("scout_auto.execute") as e:
            result=shared.daily_worker(rpc,qualify=True)
            self.assertEqual(result["status"],"partial")
            self.assertEqual(result["coverage"]["status"],"no_valid_reads")
            e.assert_not_called()
    def test_hold_excludes_tracked_domain_and_future_card(self):
        c=core.db(":memory:");feed.init(c)
        registered(c,1,domain="fixture.example",company="Fixture Games Ltd")
        registered(c,2,domain="other.example",company="Other Games")
        feed.put(c,"suppressed_publishers",["fixture games"]);c.commit()
        registered(c,3,domain="gemini.google.com",company="Fixture AI")
        self.assertNotIn("gemini.google.com",scout_appads.groups(c,feed))
        self.assertNotIn("fixture.example",scout_appads.groups(c,feed))
        self.assertIn("other.example",scout_appads.groups(c,feed))
        self.assertTrue(tab.is_completed(c,card(1,company="Fixture Games Ltd")))
        self.assertTrue(tab.is_completed(c,card(2,company="Fixture Games Ltd")))
        self.assertFalse(tab.is_completed(c,card(2,company="Other Games")))
        feed.put(c,"suppressed_publishers",["FIXTURE.EXAMPLE"]);c.commit()
        self.assertTrue(feed.prospect_hold(c,"Fixture Games Ltd"))
        self.assertNotIn("fixture.example",scout_appads.groups(c,feed))
        feed.put(c,"suppressed_publishers",["com.test.app1"]);c.commit()
        self.assertTrue(feed.prospect_hold(c,"Fixture Games Ltd"))
        c.close()
if __name__=="__main__":unittest.main()
