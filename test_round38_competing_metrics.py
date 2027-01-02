import unittest,os
from unittest.mock import patch
from pitch import strategic_case_hooks, specific_case_hook, ranked_suggest
from opportunity_reasoning import historical_metric_scope
import test_round25_format_compatibility as fixtures

class CompetingMetrics(unittest.TestCase):
    def replay(self):
        from signal_engine import Desk
        def row(u,t,b):return dict(url=u,title=t,excerpts=[b],full_content=b)
        first=fixtures.OPEN_BODY.replace("doubling app open revenue","doubling app open revenue; the format share of overall earnings rose from 12% to 17%")
        second=fixtures.BODY.replace("Overall revenue increased","Overall revenue increased about 10%")
        articles=[row(fixtures.CASE,"Instabridge boosts revenue with rewarded interstitial",second),row(fixtures.OPEN,"Instabridge doubles app open revenue with AdMob Mediation",first)]
        class Client:
            def search(self,objective,queries):
                if "exact official Google Play" in objective:return {"results":[row(fixtures.STORE,fixtures.A+" - Apps on Google Play",f"[{fixtures.OWNER}](https://play.google.com/store/apps/dev?id=5766113960745724007)\nContains ads\nIn-app purchases\nMobile Internet, WiFi map and eSIM.")]}
                return {"results":articles}
            def fetch_articles(self,urls,objective):return {"results":[x for x in articles if x["url"] in urls]}
        with patch("signal_engine.signals",return_value=None):
            return Desk(lambda:Client()).research(fixtures.ID,deep=True)
    def test_actual_competing_cases_and_ui(self):
        r=self.replay();p=r["recommendation"]
        self.assertEqual(p["angle"],"Historical rewarded connectivity access")
        reason=next(x["reason"] for x in p["decision"]["competing_strategies"] if x["angle"]=="Historical app-open auction strategy")
        self.assertIn("overall revenue versus app-open format revenue",reason)
        self.assertIn("voluntary service benefit",reason)
        self.assertIn("assigned eligible user",reason)
        self.assertNotIn("10%",p["linkedin_opener"])
        from streamlit.testing.v1 import AppTest
        from qa_budget import PublicBudget
        with patch.dict(os.environ,{"PUBLISHER_SIGNAL_PUBLIC_QA":"1"}),patch("signal_engine.Desk.research",return_value=r),patch("qa_budget.PUBLIC_BUDGET",PublicBudget(gap=0)):
            at=AppTest.from_file("streamlit_app.py").run(timeout=30)
            next(w for w in at.text_input if w.label.startswith("Android package")).set_value(fixtures.ID)
            next(w for w in at.button if w.label=="Research").click().run(timeout=30)
            self.assertFalse(at.exception)
            self.assertIn("rewarded interstitial",next(w for w in at.text_area if w.label=="LinkedIn opener (draft only)").value)
    def test_named_adaptive_and_unnamed_auction(self):
        app="Bubble Shooter Genies"
        body="Bigcool tested adaptive banners on Bubble Shooter Genies. They rolled out the banners to 30% of Android users for 20 days, measuring banner revenue and user experience. Banner eCPM increased 25% and banner revenue rose 23%. They A/B tested bidding in one of their games using a waterfall comparison, releasing the beta to 50% of Android users. For the bidding experiment, they tracked eCPM and ARPU."
        case=dict(source="https://admob.google.com/home/resources/bigcool-test",title="Bigcool grows banner yield",_text=body,exact_app=True,monetization=True,partner_case=True,read_mode="page text")
        candidates=strategic_case_hooks(case,app,{})
        self.assertIn("Historical adaptive banner rollout",[c[0] for c in candidates])
        self.assertNotIn("Historical bidding and waterfall strategy",[c[0] for c in candidates])
        specific=specific_case_hook(case,app)
        self.assertNotEqual(specific[0] if specific else None,"Historical bidding and waterfall strategy")
        named=body.replace("one of their games","Bubble Shooter Genies")
        self.assertIn("Historical bidding and waterfall strategy",[c[0] for c in strategic_case_hooks(dict(case,_text=named),app,{})])
        self.assertFalse(strategic_case_hooks(dict(case,exact_app=False),app,{}))
    def test_share_not_growth(self):
        opt=dict(angle="Historical app-open auction strategy",case_exact_app=True)
        self.assertIsNone(historical_metric_scope(opt,"The app-open ad format accounted for 17% of overall revenue."))
        self.assertIsNone(historical_metric_scope(dict(opt,case_exact_app=False),"The team doubled app-open revenue."))
