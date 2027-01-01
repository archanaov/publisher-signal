import unittest
from test_scout_outreach import brief,CARD
from scout_outreach import audience,draft_plan,recipient_focus,contact_route

class ContactRoutes(unittest.TestCase):
    def test_confirmed_acquisition_role_referral_not_pitch(self):
        r=brief()
        p=draft_plan(r,CARD,audience(r,CARD),"Jane Smith","Head of User Acquisition","jane@example.org",True)
        self.assertTrue(p["draft_ready"]);self.assertEqual(p["contact_route"],"referral")
        self.assertEqual(p["recipient"],"jane@example.org")
        self.assertIn("Hi Jane",p["body"]);self.assertIn("best person",p["linkedin"])
        self.assertNotIn("banner floor",p["body"]);self.assertIn("banner floor",p["angle"])
        self.assertEqual(recipient_focus("Head of User Acquisition"),"Ad monetization")
        self.assertNotIn("AppGoblin",p["body"])
    def test_mixed_or_unconfirmed_roles_do_not_create_referral(self):
        r=brief()
        for role in ("Ad Monetization & User Acquisition Director","Head of Partnerships","CTO"):
            self.assertEqual(contact_route(role),"direct")
            self.assertEqual(draft_plan(r,CARD,audience(r,CARD),"Jane",role,"",True)["contact_route"],"direct")
        p=draft_plan(r,CARD,audience(r,CARD),"Jane","Recruiter","jane@example.org",False)
        self.assertEqual(p["contact_route"],"team");self.assertEqual(p["recipient"],"")
        self.assertNotIn("Hi Jane",p["body"])
        self.assertFalse(draft_plan(r,CARD,audience(brief(7000),CARD),"Jane","Recruiter","",True)["draft_ready"])
    def test_authenticated_actual_ui(self):
        import os,tempfile
        from unittest.mock import patch
        from streamlit.testing.v1 import AppTest
        from hashlib import pbkdf2_hmac
        import gtm_scout_core as core,gtm_scout_feed as feed,gtm_scout_tab as tab,scout_shared as shared
        from test_scout_shared import Fixture
        fixture=Fixture()
        c=core.db(":memory:");feed.init(c)
        x=feed.make_card("Verified app discovery","Reviewed public source","Example Transit","https://example.org/news",core.now(),app="Train Planner",bundle=CARD["bundle"],store=brief()["identity"]["source"],event="launch",publication_date=core.now()[:10],programmatic_evidence=brief()["identity"]["source"])
        feed.append_cards(c,[x])
        fixture.state["scout_state"].update(shared.snapshot(c));c.close()
        rpc=shared.RPC("https://abcdefghijklmnopqrst.supabase.co","fixture-key",fixture.transport)
        salt=b"0"*16;token=salt.hex()+":"+pbkdf2_hmac("sha256",b"fixture",salt,600000).hex()
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{"PUBLISHER_SIGNAL_DB":tmp+"/book.sqlite"}),patch("scout_shared.configuration",return_value=rpc),patch.object(core.Net,"raw",side_effect=AssertionError("No network")),patch("signal_engine.Desk.research",return_value=dict(brief(),evidence=[],errors=[],searches=0,elapsed_sec=0,efficient_early_exit=True)) as research:
            at=AppTest.from_file("streamlit_app.py");at.secrets["PUBLISHER_SIGNAL_ACCESS"]=token
            at.run(timeout=30);at.sidebar.text_input[0].set_value("fixture");at.sidebar.button[0].click().run(timeout=30)
            k=tab.lead_id(x);at.button(key="scout_research_"+k).click().run(timeout=30)
            self.assertFalse(at.exception)
            at.text_input(key="scout_poc_name_"+k).set_value("Jane").run(timeout=30)
            at.text_input(key="scout_poc_title_"+k).set_value("Head of User Acquisition").run(timeout=30)
            at.checkbox(key="scout_poc_verified_"+k).check().run(timeout=30)
            self.assertFalse(at.exception);self.assertEqual(research.call_count,1)
            self.assertTrue(any("Referral first" in w.value for w in at.info))
            self.assertTrue(any("best person" in w.value for w in at.text_area))
            self.assertNotIn("Jane",str(fixture.state))
        self.assertFalse(fixture.budget)
if __name__=="__main__":unittest.main()
