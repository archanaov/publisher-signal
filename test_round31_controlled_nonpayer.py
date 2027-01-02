"""Independent case replay with synthetic paraphrases, no provider requests."""
import os,unittest
from unittest.mock import patch
from public_google import GooglePublic
from signal_engine import Desk,partner_named_app_case
from case_actions import action_candidates,controlled_nonpayer_rollout

PKG="com.everywear.game5"
STORE="https://play.google.com/store/apps/details?id="+PKG
APP="Merge Mansion: Puzzles & Story"
OWNER="Metacore Games Oy"
URL="https://unity.com/resources/metacore"
TITLE="How Metacore grew IAP and ARPDAU 5x among non-payers"
BODY=("Metacore Games is the developer of Merge Mansion. The team initially relied on in-app purchases. "
      "They started by testing six rewarded ad placements in two markets among D30+ non-payers. "
      "Later they expanded the tested placements to non-paying players worldwide and added additional networks. "
      "The ad implementation generated incremental revenue for Merge Mansion. "
      "They reported 5x uplift in IAP and ARPDAU when comparing the control group to the enabled group that received ads in the A/B test. "
      "The test involved non-payers over 30 days into playing the title. "
      "Ads allowed players to continue tasks while the team refined the reward economy.")
IDENT=dict(app=APP,publisher=OWNER,store_id=PKG,source=STORE,ads_disclosed=True,iap_disclosed=True,category="Puzzle")
ANGLE="Historical controlled non-payer rewarded rollout"
def research():
    def row(u,t,b):return dict(url=u,title=t,full_content=b,excerpts=[b])
    class G(GooglePublic):
        def listing(self,ident):return dict(IDENT)
        def cases(self,ident):return []
    class Client:
        def search(self,*a,**kw):return {"results":[row(URL,TITLE,BODY)]}
        def fetch(self,*a,**kw):return {"results":[row(STORE,APP+" - Google Play",OWNER+"\nContains ads\nIn-app purchases\nApp listing.")]}
        def fetch_articles(self,urls,objective):return {"results":[row(URL,TITLE,BODY) for u in urls if u==URL]}
    with patch("public_partner.HUBS",[]),patch("signal_engine.signals",return_value=None):
        return Desk(lambda:Client(),google_factory=lambda:G(fetch=lambda u:b"")).research(PKG,deep=True,economical=True)
class NonpayerControl(unittest.TestCase):
    def test_scope(self):
        self.assertTrue(partner_named_app_case(IDENT,TITLE,BODY,PKG))
        self.assertFalse(partner_named_app_case(dict(IDENT,app="Merge Mansion Pro: Puzzles & Story"),TITLE,BODY,PKG))
        self.assertFalse(partner_named_app_case(dict(IDENT,publisher="Different Games Oy"),TITLE,BODY,PKG))
    def test_guard(self):
        c=dict(source=URL,title=TITLE,exact_app=True,monetization=True,partner_case=True,read_mode="page text")
        def names(b,**kw):return [a[0] for a in action_candidates(dict(c,_text=b)|kw,APP)]
        self.assertIn(ANGLE,names(BODY))
        for b in (BODY.replace("testing six","planned six"),BODY.replace("D30+ non-payers","all players"),BODY.replace("control group","self-selected non-viewers"),BODY.replace("for Merge Mansion","for another game"),BODY.replace("non-payers over 30 days","all players")):
            self.assertNotIn(ANGLE,names(b))
        self.assertNotIn(ANGLE,names(BODY.replace("non-payers over 30 days","non-payers over 60 days")))
        self.assertIn(ANGLE,names(BODY.replace("D30+","D60+").replace("over 30 days","over 60 days")))
        self.assertNotIn(ANGLE,names(BODY,exact_app=False))
        self.assertNotIn(ANGLE,names(BODY,partner_case=False))
    def test_collector(self):
        r=research()
        self.assertEqual(r["recommendation"]["angle"],ANGLE,r["recommendation"])
        self.assertIn("tested non-payer cohort",r["recommendation"]["decision"]["validation"])
        self.assertIn("before ad opt-in",r["recommendation"]["decision"]["validation"])
    def test_streamlit(self):
        from streamlit.testing.v1 import AppTest
        from qa_budget import PublicBudget
        r=research()
        with patch.dict(os.environ,{"PUBLISHER_SIGNAL_PUBLIC_QA":"1"}),patch("signal_engine.Desk.research",return_value=r),patch("qa_budget.PUBLIC_BUDGET",PublicBudget(gap=0)):
            at=AppTest.from_file("streamlit_app.py").run(timeout=30)
            next(w for w in at.text_input if w.label.startswith("Android package")).set_value(PKG)
            next(w for w in at.button if w.label=="Research").click().run(timeout=30)
            self.assertFalse(at.exception)
            opener=next(w for w in at.text_area if w.label=="LinkedIn opener (draft only)").value
            self.assertIn("reward",opener)
            self.assertLessEqual(len(opener),300)
            self.assertNotIn("5x",opener)
            self.assertNotIn("Unity",opener)
