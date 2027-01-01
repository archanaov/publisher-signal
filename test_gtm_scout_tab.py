import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import gtm_scout_core as core
import gtm_scout_tab as tab
import gtm_scout_feed as feed
from test_gtm_scout_v2 import BA, record
from test_gtm_scout_core import Fixture

class TabTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.p=Path(self.tmp.name)/"a.sqlite"
        self.q=Path(self.tmp.name)/"b.sqlite"
    def test_backup_budget_and_reviews(self):
        with tab.private_db(self.p) as c:
            core.ingest(c,dict(kind="BA",raw=BA+record))
            c.execute("insert into budget values(?)",(core.time.time(),))
        with tab.private_db(self.p) as c: blob=tab.backup(c)
        with tab.private_db(self.q) as c:tab.restore(c,blob)
        with tab.private_db(self.q) as c:
            self.assertEqual(tab.quota(c),1)
            self.assertEqual(core.records(c,tab.latest(c))[0]["gate"],"Qualified")
            with self.assertRaises(ValueError):tab.restore(c,blob)
    def test_daily_gate(self):
        with tab.private_db(self.p) as c:
            tab.run_scan(c,"in","10024",1,set(),net=Fixture())
            with self.assertRaisesRegex(ValueError,"24 hours"):tab.run_scan(c,"in","10024",1,set(),net=Fixture())
    def test_no_unreviewed_hosts(self):
        for value in ["https://example.org", "localhost","example.org/abc","foo.internal"]:
            with self.assertRaises(ValueError):tab.check_hosts(value)
        self.assertEqual(tab.check_hosts("example.org"),{"example.org"})
    def test_app_render_fixture_import_no_network(self):
        try:from streamlit.testing.v1 import AppTest
        except ImportError:self.skipTest("Streamlit not installed")
        with patch.dict(os.environ,{"GTM_SCOUT_DB":str(self.p)}),patch.object(core.Net,"raw",side_effect=AssertionError("Network forbidden")):
            at=AppTest.from_string("import streamlit as st\nfrom gtm_scout_tab import render_gtm_scout\nrender_gtm_scout(st)").run(timeout=15)
            self.assertFalse(at.exception)
            self.assertEqual([e.key for e in at.text_area],["scout_history_batch_ids","scout_private_hold"])
            at.checkbox(key="scout_show_advanced").check().run(timeout=15)
            at.selectbox(key="gtm_scout_kind").select("BA")
            at.text_area(key="gtm_scout_import_text").set_value(BA+record)
            at.button(key="gtm_scout_import").click().run(timeout=15)
            self.assertFalse(at.exception)
            self.assertEqual(len(at.dataframe),1)
            self.assertEqual(at.dataframe[0].value.iloc[0]["gate"],"Qualified")
            at2=AppTest.from_string("import streamlit as st\nfrom gtm_scout_tab import render_gtm_scout\nrender_gtm_scout(st)").run(timeout=15)
            self.assertFalse(at2.exception)
            self.assertEqual(len(at2.dataframe),0)
            at2.checkbox(key="scout_show_advanced").check().run(timeout=15)
            self.assertEqual(at2.dataframe[0].value.iloc[0]["gate"],"Qualified")

    def test_paste_sellers_link_no_auto_approval(self):
        url="https://network.example.org/sellers.json"
        with tab.private_db(self.p) as c:
            self.assertEqual(tab.queue_seller_link(c,url),"queued")
            self.assertEqual(tab.queue_seller_link(c,url),"already queued")
            self.assertEqual(tab.seller_queue(c),[url])
            self.assertFalse(any(x["url"]==url for x in tab.seller_watchlist(c)))
            self.assertEqual(tab.quota(c),0)
            for bad in ("http://network.example.org/sellers.json","https://network.example.org/sellers.json?token=secret","https://localhost/sellers.json","https://127.0.0.1/sellers.json","https://network.example.org/","https://user:pass@network.example.org/sellers.json"):
                with self.assertRaises(ValueError):tab.queue_seller_link(c,bad)
            c.commit()
            data=tab.backup(c)
        with tab.private_db(self.q) as c:
            tab.restore(c,data)
            self.assertEqual(tab.seller_queue(c),[url])
    def test_paste_link_visible_in_normal_scout(self):
        try:from streamlit.testing.v1 import AppTest
        except ImportError:self.skipTest("Streamlit not installed")
        with patch.dict(os.environ,{"GTM_SCOUT_DB":str(self.p)}),patch.object(core.Net,"raw",side_effect=AssertionError("Network forbidden")):
            at=AppTest.from_string("import streamlit as st\nfrom gtm_scout_tab import render_gtm_scout\nrender_gtm_scout(st)").run(timeout=15)
            self.assertFalse(at.exception)
            at.text_input(key="scout_pending_url").set_value("https://network.example.org/sellers.json")
            at.button(key="FormSubmitter:scout_quick_seller_link-Add link").click().run(timeout=15)
            self.assertFalse(at.exception)
            self.assertTrue(any("Saved for review" in x.value for x in at.success))
            self.assertTrue(any("network.example.org/sellers.json" in x.value for x in at.markdown))
        with tab.private_db(self.p) as c:
            self.assertEqual(tab.seller_queue(c),["https://network.example.org/sellers.json"])
            self.assertEqual(tab.quota(c),0)
    def test_simple_view_named_hire_first_and_excludes_nonads(self):
        try:from streamlit.testing.v1 import AppTest
        except ImportError:self.skipTest("Streamlit not installed")
        with tab.private_db(self.p) as c:
            feed.append_cards(c,[
                feed.make_card("Current relevant opening (first seen)","Sample","Example Games","https://example.org/jobs","2026-12-23",role="Ad Monetization Manager",ownership_source="https://example.org/careers"),
                feed.make_card("Official dated monetization appointment","Sample","Example Media","https://example.org/news","2026-12-20",role="Head of Programmatic Advertising",person="Jane Smith",publication_date="2026-12-20"),
                feed.make_card("Recent verified release","Sample","Unverified AI App","https://example.org/app","2026-12-23",bundle="123456")
            ])
        with patch.dict(os.environ,{"GTM_SCOUT_DB":str(self.p)}),patch.object(core.Net,"raw",side_effect=AssertionError("Network forbidden")):
            at=AppTest.from_string("import streamlit as st\nfrom gtm_scout_tab import render_gtm_scout\nrender_gtm_scout(st)").run(timeout=15)
            self.assertFalse(at.exception)
            visible=[e.value for e in at.markdown]
            joined=" ".join(visible)
            self.assertLess(joined.index("Example Media"),joined.index("Example Games"))
            self.assertIn("Jane Smith",joined)
            self.assertIn("no hire identified",joined)
            self.assertNotIn("Unverified AI App",joined)
            self.assertNotIn("rolling-day HTTP",joined)
            with tab.private_db(self.p) as c:
                media=next(x for x in feed.cards(c) if x["company"]=="Example Media")
            at.button(key="scout_hold_"+tab.lead_id(media)).click().run(timeout=15)
            self.assertFalse(at.exception)
            self.assertNotIn("scout_research_"+tab.lead_id(media),[x.key for x in at.button])
            with tab.private_db(self.p) as c:
                self.assertIn("example media",feed.get(c,"suppressed_publishers",[]))
            self.assertEqual([e.key for e in at.text_area],["scout_history_batch_ids","scout_private_hold"])

if __name__=="__main__":unittest.main()
