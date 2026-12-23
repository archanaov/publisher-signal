import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import gtm_scout_core as core
import gtm_scout_tab as tab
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
            at.selectbox(key="gtm_scout_kind").select("BA")
            at.text_area(key="gtm_scout_import_text").set_value(BA+record)
            at.button(key="gtm_scout_import").click().run(timeout=15)
            self.assertFalse(at.exception)
            self.assertEqual(len(at.dataframe),1)
            self.assertEqual(at.dataframe[0].value.iloc[0]["gate"],"Qualified")
            at2=AppTest.from_string("import streamlit as st\nfrom gtm_scout_tab import render_gtm_scout\nrender_gtm_scout(st)").run(timeout=15)
            self.assertFalse(at2.exception)
            self.assertEqual(at2.dataframe[0].value.iloc[0]["gate"],"Qualified")

if __name__=="__main__":unittest.main()
