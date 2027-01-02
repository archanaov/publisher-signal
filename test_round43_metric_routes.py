import os, unittest
from unittest.mock import patch
from case_actions import scoped_revenue_route, action_candidates
from signal_engine import Desk
from pitch import ranked_suggest
from qa_budget import PublicBudget
APP="Example Racer: Car Driving Game"
OWNER="Example Games Ltd"
PKG="com.example.racing"
STORE="https://play.google.com/store/apps/details?id="+PKG
IDENT=dict(app=APP,publisher=OWNER,store_id=PKG,source=STORE,ads_disclosed=True,iap_disclosed=True,category="Racing")
URL="https://admob.google.com/home/resources/example-racer"
TITLE="Example Games doubles revenue and boosts retention 30%"
BODY=("Example Games operates its title Example Racer, a multiplayer racing game. "
      "The team used Firebase A/B tests to implement banner ads, boosting in-app ad revenue by 105% over three months while maintaining user experience. "
      "They reinvested into paid acquisition. The user acquisition campaigns produced 30% more IAP revenue and D4 retention from 26% to 28% for those cohorts.")
PMP=("Example Local News is a mobile news app. The publisher partnered with a vendor to launch private marketplace deals. "
      "The historic case reported a YoY increase in PMP revenue across vendor-monetized inventory and revenue from vendor-sourced deals; open market revenue grew separately.")
BANNER="Historical banner experiment with separate acquisition outcomes"
DEAL="Historical source-scoped PMP demand"

def row(body,**kw):
    return dict(source=URL,title=TITLE,_text=body,partner_case=True,exact_app=True,monetization=True,read_mode="page text")|kw
def replay():
    import test_round31_controlled_nonpayer as fx
    with patch.object(fx,"APP",APP),patch.object(fx,"OWNER",OWNER),patch.object(fx,"IDENT",IDENT),patch.object(fx,"PKG",PKG),patch.object(fx,"STORE",STORE),patch.object(fx,"URL",URL),patch.object(fx,"TITLE",TITLE),patch.object(fx,"BODY",BODY):
        return fx.research()

class Metrics(unittest.TestCase):
    def test_banner_body_not_headline(self):
        self.assertEqual(scoped_revenue_route(row(BODY),APP),BANNER)
        self.assertIsNone(scoped_revenue_route(row(BODY.replace("A/B tests to implement banner ads","planned banner ads")),APP))
        self.assertIsNone(scoped_revenue_route(row(BODY,exact_app=False),APP))
        self.assertIsNone(scoped_revenue_route(row(BODY,read_mode="search preview"),APP))
        self.assertNotIn("30%",action_candidates(row(BODY),APP)[0][2])
    def test_deal_metrics(self):
        self.assertEqual(scoped_revenue_route(row(PMP),"Example Local News"),DEAL)
        self.assertIsNone(scoped_revenue_route(row(PMP),"Example Local News Lite"))
        self.assertIsNone(scoped_revenue_route(row(PMP.replace("across vendor-monetized inventory","globally").replace("from vendor-sourced deals","overall")),"Example Local News"))
        a=action_candidates(row(PMP),"Example Local News")[0]
        self.assertIn("partner inventory",a[1])
        self.assertIn("private deals",a[2])
        self.assertNotIn("107%",a[2])
    def test_deal_replay(self):
        import test_round31_controlled_nonpayer as fx
        app="Example Local News"
        ident=dict(IDENT,app=app,publisher="Example Publishing")
        body=PMP.replace("Example Local News is a mobile news app.","Example Publishing operates Example Local News, a mobile news app.")
        url="https://pubmatic.com/case-studies/example-local-news"
        with patch.object(fx,"APP",app),patch.object(fx,"OWNER","Example Publishing"),patch.object(fx,"IDENT",ident),patch.object(fx,"PKG",PKG),patch.object(fx,"STORE",STORE),patch.object(fx,"URL",url),patch.object(fx,"TITLE","Example Local News increases PMP revenue"),patch.object(fx,"BODY",body):
            result=fx.research()
        self.assertTrue(any(e.get("exact_app") and e.get("monetization") for e in result["evidence"]),result["evidence"])
        self.assertEqual(result["recommendation"]["angle"],DEAL,result["recommendation"])
        self.assertIn("displaced open-market",result["recommendation"]["decision"]["validation"])
    def test_replay_ui(self):
        result=replay()
        self.assertTrue(any(e.get("exact_app") and e.get("monetization") for e in result["evidence"]),result["evidence"])
        self.assertEqual(result["recommendation"]["angle"],BANNER,result["recommendation"])
        from streamlit.testing.v1 import AppTest
        with patch.dict(os.environ,{"PUBLISHER_SIGNAL_PUBLIC_QA":"1"}),patch.object(Desk,"research",return_value=result),patch("qa_budget.PUBLIC_BUDGET",PublicBudget(gap=0)):
            at=AppTest.from_file("streamlit_app.py").run(timeout=30)
            next(w for w in at.text_input if w.label.startswith("Android package")).set_value(PKG)
            next(w for w in at.button if w.label=="Research").click().run(timeout=30)
            self.assertFalse(at.exception)
            opener=next(w for w in at.text_area if w.label=="LinkedIn opener (draft only)").value
            self.assertIn("banner",opener)
            self.assertLessEqual(len(opener),300)
            self.assertNotIn("30%",opener)
