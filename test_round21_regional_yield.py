"""Source-backed replay: market-level historical outcomes are not today's traffic."""
import os, unittest
from unittest.mock import patch
from case_actions import action_candidates
from signal_engine import Desk,store_signals
from pitch import ranked_suggest
from public_google import GooglePublic
from analyze_outreach import format_drafts
PKG="com.weplaydots.twodotsandroid"
APP="Two Dots: Brain Puzzle Games"
STORE="https://play.google.com/store/apps/details?id="+PKG
CASE="https://admob.google.com/home/resources/playdots-inc-sees-28-percent-ad-revenue-uplift-with-admob-mediation/"
TITLE="Playdots, Inc. sees 28% ad revenue uplift with AdMob mediation"
# Paraphrased historical sequential-rollout case, not a randomized trial.
BODY=("Playdots tested AdMob mediation in its puzzle game [Two Dots]("+STORE+"). "
      "Their test showed ad revenue growth of 28%, increased ARPDAU by 21%, and outside of the United States a 60% boost in CPM. "
      "Android implementation came before network optimization and subsequent iOS rollout. "
      "The earlier comparison measured sixty days before and after the complete implementation. "
      "The publisher wanted more brand advertising and reduced mediation workload.")
ANGLE="Historical regional yield comparison"
I=dict(app=APP,publisher="PlayDots",store_id=PKG,source=STORE,ads_disclosed=True,
       **store_signals("Connect dots, solve puzzles. Optional in-game purchases."))
I["iap_disclosed"]=True
def case(body=BODY,**kwargs):
    return dict(source=CASE,scope=APP,exact_app=True,monetization=True,partner_case=True,acquisition=False,date=None,read_mode="page text",_text=body,**kwargs)
class RegionalYield(unittest.TestCase):
    def test_market_cited_not_current_traffic(self):
        r=ranked_suggest(I,[case()])
        self.assertEqual(r["angle"],ANGLE,str(r))
        draft=r["linkedin_opener"]
        self.assertIn("regional brand",draft)
        self.assertNotIn("60%",draft)
        self.assertNotIn("India",draft)
        self.assertNotIn("Android",draft)
        self.assertIn("country mix",r["decision"]["validation"])
        self.assertIn("IAP conversion",r["decision"]["validation"])
    def test_guards(self):
        for b in (BODY.replace("tested","plans to test"),
                  BODY.replace("Their test","Another app"),
                  BODY.replace("outside of the United States","worldwide"),
                  BODY.replace("a 60% boost in CPM","a 60% increase in installs"),
                  "The publisher tested mediation across its portfolio. "+BODY.split(". ",1)[1],
                  BODY.replace("Their test showed","Their test could show")):
            self.assertNotIn(ANGLE,[x[0] for x in action_candidates(case(b),APP)],b)
        self.assertNotIn(ANGLE,[x[0] for x in action_candidates(dict(case(),context_only=True),APP)])
        self.assertNotIn(ANGLE,[x[0] for x in action_candidates(dict(case(),read_mode="search preview"),APP)])
    def test_actual_desk_replay(self):
        class G(GooglePublic):
            def listing(self,ident):return dict(I)
            def cases(self,identity):return []
        def row(url,title,body):return dict(url=url,title=title,full_content=body,excerpts=[body])
        class Client:
            def search(self,*a,**k):return {"results":[row(CASE,TITLE,BODY)]}
            def fetch(self,*a,**k):return {"results":[row(STORE,APP+" - Google Play","PlayDots\nContains ads\nIn-app purchases\nConnect dots and solve puzzles.")]}
            def fetch_articles(self,urls,objective):return {"results":[row(CASE,TITLE,BODY) for u in urls if u==CASE]}
        with patch("public_partner.HUBS",[]),patch("signal_engine.signals",return_value=None):
            r=Desk(lambda:Client(),google_factory=lambda:G(fetch=lambda u:b"")).research(PKG,deep=True,economical=True)
        self.assertEqual(r["recommendation"]["angle"],ANGLE,str(r))
        self.assertIn(CASE,r["recommendation"]["sources"])
        self.assertIn("Regional ad yield",format_drafts(r)["subject"])
        self.assertIn("country mix",format_drafts(r)["email"])
    def test_actual_streamlit_entry(self):
        from streamlit.testing.v1 import AppTest
        from qa_budget import PublicBudget
        d=ranked_suggest(I,[case()]);r=dict(input=PKG,identity=I,recommendation=d,pitch=d["opener"],errors=[],evidence=[],searches=0,elapsed_sec=0)
        with patch.dict(os.environ,{"PUBLISHER_SIGNAL_PUBLIC_QA":"1"}),patch("signal_engine.Desk.research",return_value=r),patch("qa_budget.PUBLIC_BUDGET",PublicBudget(gap=0)):
            at=AppTest.from_file("streamlit_app.py").run(timeout=30)
            next(w for w in at.text_input if w.label.startswith("Android package")).set_value(PKG)
            next(w for w in at.button if w.label=="Research").click().run(timeout=30)
            self.assertFalse(at.exception)
            self.assertIn("regional brand",next(w for w in at.text_area if w.label=="LinkedIn opener (draft only)").value)
