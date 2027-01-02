import unittest
from datetime import date,timedelta
from copy import deepcopy
from scout_outreach import audience,draft_plan,recipient_focus

APP={"app":"Train Planner","publisher":"Example Transit","source":"https://play.google.com/store/apps/details?id=com.example.train","ads_disclosed":True}
CARD={"company":"Example Transit","bundle":"com.example.train"}
CASE="https://example.com/news/monetization"
def brief(mau=8000):
    return {"identity":deepcopy(APP),"appgoblin":{"status":"ok","source":"https://appgoblin.info/apps/com.example.train","summaries":{"summary":{"market_status":"PUBLISHED","metrics":{"Estimated monthly active users":mau}}}},
     "evidence":[{"source":CASE,"read_mode":"page text","monetization":True,"exact_app":True}],
     "recommendation":{"angle":"Historical banner floor testing","why":"Earlier study documents banner floor testing.","sources":[CASE,APP["source"]],"case_exact_app":True,
     "level":"evidence_based","selected_usp":{"key":"Lightweight integration and fail-safe","why":"Protect live status experience","line":"TapMind could bring additional demand with a lightweight integration."},
     "opener":"I read about Train Planner's earlier banner floor tests. Could TapMind improve yield from eligible banners without delaying live status? Open to a quick call?",
     "linkedin_opener":"I read about Train Planner's earlier banner tests. Could TapMind help improve yield on eligible banners without delaying live status? Open to a quick call?",
     "alternatives":[{"angle":"Regional demand","why":"Secondary hypothesis","source":APP["source"],"score":60}]}}
class Outreach(unittest.TestCase):
    def test_strict_typed_mau_and_dau(self):
        r=brief(7000)
        self.assertFalse(audience(r,CARD)["qualified"])
        self.assertTrue(audience(brief(7001),CARD)["qualified"])
        self.assertFalse(audience(brief("8000"),CARD)["qualified"])
        self.assertFalse(audience(r,CARD,5000,True,date.today())["qualified"])
        self.assertTrue(audience(r,CARD,5001,True,date.today())["qualified"])
        self.assertFalse(audience(r,CARD,6000,False,date.today())["qualified"])
        self.assertFalse(audience(r,CARD,6000,True,date.today()-timedelta(days=31))["qualified"])
    def test_bad_identity_and_provider_mismatch(self):
        r=brief(9000);r["appgoblin"]["source"]="https://appgoblin.info/apps/com.other.app"
        self.assertFalse(audience(r,CARD)["qualified"])
        self.assertFalse(audience(brief(),{"company":"Wrong","bundle":"com.bad.app"})["qualified"])
        r=brief();r["identity"]["availability_unverified"]=True
        self.assertFalse(audience(r,CARD)["qualified"])
        r=brief();r["appgoblin"]["summaries"]["summary"]["market_status"]="REMOVED"
        self.assertFalse(audience(r,CARD)["qualified"])
        r=brief();r["identity"]["ads_disclosed"]=False
        self.assertFalse(audience(r,CARD)["qualified"])
    def test_draft_gate_and_poc_private(self):
        r=brief();q=audience(r,CARD)
        plan=draft_plan(r,CARD,q,"Jane Smith","CTO","jane@example.org",True)
        self.assertTrue(plan["draft_ready"])
        self.assertIn("Hi Jane",plan["body"])
        self.assertIn("live status",plan["body"])
        self.assertIn("stability",plan["body"])
        self.assertIn("historical",plan["evidence_type"])
        self.assertEqual(plan["recipient"],"jane@example.org")
        self.assertNotIn("AppGoblin",plan["body"])
        self.assertIn("Regional demand",plan["alternatives"][0]["angle"])
        p=draft_plan(r,CARD,q,"Jane","CTO","jane@example.org",False)
        self.assertEqual(p["recipient"],"")
        self.assertIn("Hi Team",p["body"])
        self.assertFalse(draft_plan(r,CARD,audience(brief(5000),CARD))["draft_ready"])
    def test_ranker_metric_remains_relevant_to_business_and_engineering(self):
        r=brief()
        r["recommendation"]["angle"]="Historical reward segmentation"
        r["recommendation"]["decision"]={"validation":"Compare total revenue per active user, paid conversion and opt-in completion. Run the comparison without adding ads to paid tiers."}
        q=audience(r,CARD)
        founder=draft_plan(r,CARD,q,"Jane","Founder","",True)
        engineer=draft_plan(r,CARD,q,"Jane","CTO","",True)
        for plan in (founder,engineer):
            self.assertTrue(plan["draft_ready"])
            self.assertIn("paid conversion and opt-in completion",plan["body"])
            self.assertNotIn("advertiser categories and markets",plan["body"])
        self.assertIn("load time and stability",engineer["body"])
    def test_private_validation_not_exported(self):
        r=brief()
        r["recommendation"]["decision"]={"validation":"Compare AppGoblin estimated MAU and revenue."}
        plan=draft_plan(r,CARD,audience(r,CARD),"Jane","CTO","",True)
        self.assertTrue(plan["draft_ready"])
        self.assertNotIn("AppGoblin",plan["body"])
        self.assertIn("stability",plan["body"])
    def test_never_publish_modeled_assertions(self):
        r=brief();q=audience(r,CARD)
        r["recommendation"]["linkedin_opener"]="AppGoblin estimates declining fill."
        self.assertFalse(draft_plan(r,CARD,q)["draft_ready"])
        r=brief();r["recommendation"]["level"]="qualification"
        self.assertFalse(draft_plan(r,CARD,q)["draft_ready"])
    def test_ios_exact_match(self):
        r=brief();r["identity"]["source"]="https://apps.apple.com/us/app/train/id123456789";r["appgoblin"]["source"]="https://appgoblin.info/apps/123456789"
        self.assertTrue(audience(r,{"bundle":"123456789"})["qualified"])
    def test_role_focus(self):
        self.assertEqual(recipient_focus("Senior Monetization Manager"),"Ad monetization")
        self.assertEqual(recipient_focus("CTO"),"Product / engineering")
        self.assertEqual(recipient_focus("Head of Partnerships"),"Business / partnerships")

class ScoutInterface(unittest.TestCase):
    def test_company_lead_research_uses_unique_verified_app(self):
        from streamlit.testing.v1 import AppTest
        from unittest.mock import patch
        import os,tempfile
        code="""
import streamlit as st
from gtm_scout_tab import render_research
import gtm_scout_core as core
import gtm_scout_feed as feed
c=core.db(":memory:")
feed.init(c)
render_research(st,{"company":"Example Transit"},"company",c)
c.close()
"""
        a={"company":"Example Transit","store":"https://play.google.com/store/apps/details?id=com.example.train","ad_evidence":"https://example.org/app-ads.txt","ad_evidence_at":__import__("gtm_scout_core").now()[:10]}
        with tempfile.TemporaryDirectory() as temp,patch.dict(os.environ,{"PUBLISHER_SIGNAL_DB":temp+"/bookmarks.sqlite"}),patch("gtm_scout_feed.apps",return_value={"com.example.train":a}),patch("signal_engine.Desk.research",return_value=brief()) as research:
            at=AppTest.from_string(code).run(timeout=30)
            self.assertFalse(at.exception)
            at.button(key="scout_research_company").click().run(timeout=30)
            self.assertFalse(at.exception)
            self.assertEqual(research.call_count,1)
            self.assertEqual(at.text_input(key="scout_research_target_company").value,"com.example.train")
            self.assertTrue(any(w.label=="Email draft (review and copy)" for w in at.text_area))

    def test_exact_lead_research_one_click_and_draft(self):
        from streamlit.testing.v1 import AppTest
        from unittest.mock import patch
        import os,tempfile
        code="""
import streamlit as st
from gtm_scout_tab import render_research
render_research(st,{"company":"Example Transit","bundle":"com.example.train"},"fixture")
"""
        with tempfile.TemporaryDirectory() as temp,patch.dict(os.environ,{"PUBLISHER_SIGNAL_DB":temp+"/bookmarks.sqlite"}),patch("signal_engine.Desk.research",return_value=brief()) as research:
            at=AppTest.from_string(code).run(timeout=30)
            self.assertFalse(at.exception)
            self.assertEqual(research.call_count,0)
            at.button(key="scout_research_fixture").click().run(timeout=30)
            self.assertFalse(at.exception)
            self.assertEqual(research.call_count,1)
            self.assertTrue(any("Qualified" in m.value for m in at.markdown))
            self.assertTrue(any(w.label=="Email draft (review and copy)" for w in at.text_area))
            self.assertTrue(any(w.label=="LinkedIn opener (draft only)" for w in at.text_area))
            at.text_input(key="scout_poc_name_fixture").set_value("Jane Smith").run(timeout=30)
            at.checkbox(key="scout_poc_verified_fixture").check().run(timeout=30)
            self.assertEqual(research.call_count,1)
            self.assertTrue(any("Hi Jane" in w.value for w in at.text_area))

class RealRankerFixture(unittest.TestCase):
    def test_distinct_value_from_ranker_across_cases(self):
        from pitch import ranked_suggest
        from signal_engine import store_signals
        specs=[
          ("Sample Alarm","com.sample.alarm","Alarm clock and wake-up alarm with challenges.","Sample Alarm tested floor prices of banner ads to improve ad revenue and preserve alarm dismissal.","Historical banner floor testing","wake-up"),
          ("Sample Puzzle","com.sample.puzzle","Daily word puzzle, hints and rewards.","Sample Puzzle implemented bidding alongside waterfall demand to increase app-open ad revenue.","Historical app-open auction strategy","app-open"),
          ("Sample Editor","com.sample.editor","Photo editing, browsing and sharing pictures.","Sample Editor integrated the SDK using the medium rectangle (MREC) native format. This supported user experience and ad revenue.","Historical native MREC strategy","MREC"),
        ]
        angles=[]
        for app,ident,features,case_text,expected,keyword in specs:
            with self.subTest(app=app):
                r=brief()
                i={**APP,"app":app,"source":"https://play.google.com/store/apps/details?id="+ident,**store_signals(features)}
                r["identity"]=i;r["appgoblin"]["source"]="https://appgoblin.info/apps/"+ident
                e={"source":CASE,"scope":app,"exact_app":True,"monetization":True,"acquisition":False,"date":"2026-08-01","read_mode":"article extract","_text":case_text}
                r["evidence"]=[e];r["recommendation"]=ranked_suggest(i,[e],r["appgoblin"],"Ad monetization")
                x={"bundle":ident}
                q=audience(r,x)
                p=draft_plan(r,x,q)
                self.assertTrue(p["draft_ready"],p.get("draft_reason"))
                self.assertEqual(p["angle"],expected)
                self.assertIn(keyword,p["linkedin"])
                self.assertNotIn("AppGoblin",p["body"])
                angles.append(p["angle"])
        self.assertEqual(len(set(angles)),3)
