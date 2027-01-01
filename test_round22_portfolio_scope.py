"""Publisher-level screen rule evidence cannot establish exact title results."""
import os,unittest
from unittest.mock import patch
from case_actions import publisher_screen_rule_case
from signal_engine import Desk,store_signals
from public_google import GooglePublic
from pitch import ranked_suggest
from analyze_outreach import format_drafts

PKG="com.hangoverstudios.free.dramashots"
APP="DramaBits: Short Drama Series"
STORE="https://play.google.com/store/apps/details?id="+PKG
CASE="https://admob.google.com/home/resources/auto-ads-for-apps-drove-36-percent-arpdau-uplift-and-170-percent-higher-impdau-for-hangover-studios/"
TITLE="Auto Ads for Apps drove +36% ARPDAU uplift and +170% higher IMPDAU for Hangover Studios"
BODY=("Hangover Studios is an Indian AI app publisher. Manual interstitial triggers required days of developer setup and encountered show rate errors. "
      "Auto Ads for Apps automated screen monetization and reduced deployment time. Results included +36% ARPDAU and +170% IMPDAU. "
      "The company started using automated screen rules with screen count and time interval to cover previously unmonetized journeys.")
ANGLE="Historical publisher screen-rule monetization"
I=dict(app=APP,publisher="Hangover Studios",store_id=PKG,source=STORE,ads_disclosed=True,
       **store_signals("Watch free short dramas, new episodes daily. Regional drama content."))
I["iap_disclosed"]=True
def case(body=BODY,**kwargs):
    result=dict(title=TITLE,source=CASE,scope="Hangover Studios",exact_app=False,monetization=True,
                partner_case=True,acquisition=False,date=None,read_mode="page text",_text=body)
    result.update(kwargs)
    return result
class PortfolioScope(unittest.TestCase):
    def test_publisher_vs_title_and_no_increase(self):
        r=ranked_suggest(I,[case()])
        self.assertEqual(r["angle"],ANGLE,str(r))
        self.assertIn("Hangover Studios",r["linkedin_opener"])
        self.assertNotIn("36%",r["linkedin_opener"])
        self.assertIn("If those rules apply to DramaBits",r["linkedin_opener"])
        self.assertIn("screen rules",r["linkedin_opener"])
        self.assertIn("unchanged screen triggers",r["decision"]["validation"])
        self.assertFalse(r["case_exact_app"])
    def test_weak_evidence_guards(self):
        for body in (BODY.replace("automated screen","will automate screen"), BODY.replace("screen count and time interval","screen count"),
                     BODY.replace("+36% ARPDAU and +170% IMPDAU","many users"), BODY.replace("Hangover Studios","Another Studio")):
            self.assertIsNone(publisher_screen_rule_case(case(body),I),body)
        for changes in ({"read_mode":"search preview"},{"exact_app":True},{"partner_case":False},{"title":"Another Studio ad results"},{"context_only":True}):
            self.assertIsNone(publisher_screen_rule_case(case(**changes),I))
        self.assertIsNone(publisher_screen_rule_case(case(),dict(I,publisher="Other Publisher")))
        self.assertNotEqual(ranked_suggest(dict(I,ads_disclosed=False),[case()])["angle"],ANGLE)
    def test_stronger_exact_app_case_wins(self):
        title_case=case("DramaBits launched rewarded ads. It let users unlock chapters in exchange for watching rewarded ads, increasing ad revenue.",exact_app=True,scope=APP,date="2026-11-01")
        r=ranked_suggest(I,[case(),title_case])
        self.assertEqual(r["angle"],"Historical reward value exchange")
        self.assertIn("unlock chapters",r["linkedin_opener"])
    def test_actual_collector(self):
        class G(GooglePublic):
            def listing(self,ident):return dict(I)
            def cases(self,identity):return []
        def row(url,title,body):return dict(url=url,title=title,full_content=body,excerpts=[body])
        class Client:
            def search(self,*a,**k):return {"results":[row(CASE,TITLE,BODY)]}
            def fetch(self,*a,**k):return {"results":[row(STORE,APP+" - Google Play","Hangover Studios\nContains ads\nIn-app purchases\nWatch free short dramas, new episodes daily.")]}
            def fetch_articles(self,urls,objective):return {"results":[row(CASE,TITLE,BODY) for u in urls if u==CASE]}
        with patch("public_partner.HUBS",[]),patch("signal_engine.signals",return_value=None):
            r=Desk(lambda:Client(),google_factory=lambda:G(fetch=lambda u:b"")).research(PKG,deep=True,economical=True)
        self.assertEqual(r["recommendation"]["angle"],ANGLE,str(r))
        self.assertIn(CASE,r["recommendation"]["sources"])
        self.assertIn("screen",format_drafts(r)["email"])
    def test_actual_streamlit_entry(self):
        from streamlit.testing.v1 import AppTest
        from qa_budget import PublicBudget
        d=ranked_suggest(I,[case()]);r=dict(input=PKG,identity=I,recommendation=d,pitch=d["opener"],errors=[],evidence=[],searches=0,elapsed_sec=0)
        with patch.dict(os.environ,{"PUBLISHER_SIGNAL_PUBLIC_QA":"1"}),patch("signal_engine.Desk.research",return_value=r),patch("qa_budget.PUBLIC_BUDGET",PublicBudget(gap=0)):
            at=AppTest.from_file("streamlit_app.py").run(timeout=30)
            next(w for w in at.text_input if w.label.startswith("Android package")).set_value(PKG)
            next(w for w in at.button if w.label=="Research").click().run(timeout=30)
            self.assertFalse(at.exception)
            self.assertIn("screen rules",next(w for w in at.text_area if w.label=="LinkedIn opener (draft only)").value)
