"""Future appointments stay researchable, but do not create ready outreach."""
import os,tempfile,time,unittest
from datetime import date,datetime,timezone,timedelta
from unittest.mock import patch
from hashlib import pbkdf2_hmac
from scout_outreach import audience,draft_plan
from test_scout_auto import card,app_brief
from gtm_scout_tab import lead_id,publisher_key
from scout_auto import matching,STATE,outcome

class AppointmentTiming(unittest.TestCase):
    def fixture(self,upcoming=True):
        today=date.today()
        x=card(1,"Official dated monetization appointment")
        x.update(person="Example Person",role="Head of Monetization",
            effective_month=((today.replace(day=28)+timedelta(days=4)).isoformat()[:7] if upcoming else (today.replace(day=1)-timedelta(days=1)).isoformat()[:7]),
            observed=datetime.fromtimestamp(time.time()-30,timezone.utc).isoformat(),
            publication_date=(today-timedelta(days=2)).isoformat())
        return x
    def test_same_month_precision_is_fail_closed(self):
        from gtm_scout_feed import appointment_start_precision,appointment_pending
        body="Alex Smith will join on January 15, 2027."
        self.assertEqual(appointment_start_precision(body,"Alex Smith","2026-12-20"),"2027-01-15")
        self.assertEqual(appointment_start_precision("Alex Smith will join on 15 January 2027.","Alex Smith","2026-12-20"),"2027-01-15")
        self.assertEqual(appointment_start_precision("Alex Smith will join in January 2027.","Alex Smith","2026-12-20"),"2027-01")
        x={"kind":"Official dated monetization appointment","effective_month":"2027-01"}
        self.assertTrue(appointment_pending(x,date(2027,1,31)))
        self.assertFalse(appointment_pending(x,date(2027,2,1)))
        x["effective_date"]="2027-01-15"
        self.assertTrue(appointment_pending(x,date(2027,1,1)))
        self.assertFalse(appointment_pending(x,date(2027,1,15)))
    def test_qualified_inventory_is_not_current_contact(self):
        x=self.fixture();r=app_brief(x);q=audience(r,x)
        self.assertTrue(q["qualified"])
        p=draft_plan(r,x,q,"Example","Head of Monetization","example@example.org",True)
        self.assertFalse(p["draft_ready"]);self.assertIn("has not started",p["draft_reason"])
        self.assertNotIn("body",p)
        x=self.fixture(False)
        self.assertTrue(draft_plan(r,x,q)["draft_ready"])
    def test_old_automatic_row_cannot_override_upcoming_appointment(self):
        x=self.fixture()
        row={"publisher":publisher_key(x["company"]),"bundle":x["bundle"],"at":time.time()-10,"status":"ready","body":"prior outreach"}
        found=matching({"row":row},x,publisher_key)
        self.assertEqual(found["status"],"hold");self.assertIn("has not started",found["qualification"]);self.assertNotIn("body",found)
    def test_private_manual_ui_holds_draft_and_shows_check_date(self):
        from streamlit.testing.v1 import AppTest
        x=self.fixture();r=app_brief(x)
        code='''import streamlit as st
from gtm_scout_tab import render_research
render_research(st,st.session_state["fixture"],"fixture")
'''
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{"PUBLISHER_SIGNAL_DB":tmp+"/book.sqlite"}),patch("signal_engine.Desk.research",return_value=r) as research:
            at=AppTest.from_string(code)
            at.session_state["fixture"]=x
            at.run(timeout=30)
            at.button(key="scout_research_fixture").click().run(timeout=30)
            self.assertFalse(at.exception)
            self.assertTrue(any("Qualified" in w.value for w in at.markdown))
            self.assertTrue(any("has not started" in w.value for w in at.info))
            self.assertTrue(any("check date, not metric period" in w.value for w in at.caption))
            self.assertFalse(any(w.label=="Email draft (review and copy)" for w in at.text_area))
            self.assertEqual(research.call_count,1)
    def test_authenticated_dashboard_shows_distinct_source_date_and_hold(self):
        from streamlit.testing.v1 import AppTest
        from test_scout_shared import Fixture
        import scout_shared as shared
        x=self.fixture();prior=self.fixture(False)
        f=Fixture();f.state["scout_state"]["cards"]=[x]
        row=outcome(app_brief(prior),prior)
        self.assertEqual(row["status"],"ready")
        row.update(publisher=publisher_key(x["company"]),bundle=x["bundle"],at=time.time()-10)
        f.state["scout_state"]["aux_attempts"]={STATE:{"version":1,"blocked_until":0,"records":{lead_id(x):row}}}
        rpc=shared.RPC("https://abcdefghijklmnopqrst.supabase.co","fixture-key",f.transport)
        salt=b"0"*16;token=salt.hex()+":"+pbkdf2_hmac("sha256",b"fixture",salt,600000).hex()
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{"PUBLISHER_SIGNAL_DB":tmp+"/book.sqlite"}),patch("scout_shared.configuration",return_value=rpc),patch("scout_auto.default_research",side_effect=AssertionError("No auto research")):
            at=AppTest.from_file("streamlit_app.py");at.secrets["PUBLISHER_SIGNAL_ACCESS"]=token
            at.run(timeout=30);at.sidebar.text_input[0].set_value("fixture");at.sidebar.button[0].click().run(timeout=30)
            self.assertFalse(at.exception)
            self.assertTrue(any("Observed "+x["observed"][:10]+" · Source dated "+x["publication_date"] in w.value for w in at.caption))
            self.assertTrue(any("has not started" in w.value for w in at.markdown))
            self.assertFalse(any(w.label=="Email draft" for w in at.text_area))
            self.assertTrue(any("0 qualified, draft-ready" in w.value for w in at.caption))

if __name__=="__main__":unittest.main()
