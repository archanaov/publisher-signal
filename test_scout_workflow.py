import os,tempfile,time,unittest
from pathlib import Path
from unittest.mock import patch
import gtm_scout_tab as tab
import gtm_scout_feed as feed
import gtm_scout_core as core

class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"scout.sqlite"
        self.runner=Path(self.tmp.name)/"runner.sqlite"
        self.x=feed.make_card("Current relevant opening (first seen)","Example","Example Games","https://example.org/jobs",core.now(),role="Ad Monetization Manager",ownership_source="https://example.org/careers",reason="Official vacancy")
        with tab.private_db(self.runner) as c:
            feed.append_cards(c,[self.x])
            self.raw=feed.daily_export(c)
        with tab.private_db(self.path) as c:feed.import_daily(c,self.raw)
    def test_completed_import_and_restore(self):
        with tab.private_db(self.path) as c:
            tab.set_completed(c,self.x,True)
            feed.import_daily(c,self.raw)
            self.assertIn(tab.lead_id(self.x),feed.get(c,"completed_leads",{}))
            blob=tab.backup(c)
        with tab.private_db(Path(self.tmp.name)/"restore.sqlite") as c:
            tab.restore(c,blob)
            self.assertIn(tab.lead_id(self.x),feed.get(c,"completed_leads",{}))
            tab.set_completed(c,self.x,False)
            self.assertFalse(feed.get(c,"completed_leads",{}))
    def test_request_idempotent_until_actual_check(self):
        with tab.private_db(self.path) as c:
            a=tab.request_run(c);self.assertTrue(tab.run_pending(c))
            self.assertEqual(a,tab.request_run(c))
            feed.import_daily(c,self.raw)
            self.assertTrue(tab.run_pending(c))
            self.assertEqual(tab.quota(c),0)
            with tab.private_db(self.runner) as runner:
                feed.put(runner,"last_run",{"at":feed.stamp(a["requested"]+1),"result":{}})
                feed.import_daily(c,feed.daily_export(runner,issued=time.time()+1))
            self.assertFalse(tab.run_pending(c))
    def test_buttons_via_authenticated_entrypoint(self):
        from streamlit.testing.v1 import AppTest
        from hashlib import pbkdf2_hmac
        salt=b"0"*16
        token=salt.hex()+":"+pbkdf2_hmac("sha256",b"fixture",salt,600000).hex()
        with patch.dict(os.environ,{"GTM_SCOUT_DB":str(self.path),"PUBLISHER_SIGNAL_DB":str(Path(self.tmp.name)/"signals.sqlite")}),patch.object(core.Net,"raw",side_effect=AssertionError("No network")),patch("signal_engine.Desk.research",return_value={"identity":None,"errors":[],"evidence":[],"searches":0,"elapsed_sec":0,"input":"Example Games"}):
            at=AppTest.from_file("streamlit_app.py")
            at.secrets["PUBLISHER_SIGNAL_ACCESS"]=token
            at.run(timeout=30)
            at.sidebar.text_input[0].set_value("fixture")
            at.sidebar.button[0].click().run(timeout=30)
            self.assertFalse(at.exception)
            k=tab.lead_id(self.x)
            at.button(key="scout_research_"+k).click().run(timeout=30)
            at.button(key="scout_research_go_"+k).click().run(timeout=30)
            self.assertFalse(at.exception)
            self.assertTrue(any("No sufficiently verified" in i.value for i in at.info))
            at.button(key="scout_done_"+k).click().run(timeout=30)
            self.assertFalse(at.exception)
            at.button(key="scout_undo_"+k).click().run(timeout=30)
            at.button(key="scout_run_today").click().run(timeout=30)
            self.assertFalse(at.exception)
            self.assertTrue(any("Run requested" in i.value for i in at.info))
        with tab.private_db(self.path) as c:
            self.assertFalse(feed.get(c,"completed_leads",{}))
            self.assertTrue(tab.run_pending(c))
            self.assertEqual(tab.quota(c),0)
