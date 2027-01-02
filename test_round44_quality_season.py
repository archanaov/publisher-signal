import os,unittest
from unittest.mock import patch
from case_actions import scoped_revenue_route, action_candidates
from qa_budget import PublicBudget
from signal_engine import Desk
import test_round43_metric_routes as fx
QUALITY="Historical creative-quality and click integrity"
SEASON="Historical seasonal yield comparison"
Q=("Example Games operates Example Racer, a multiplayer racing game with ads. "
   "The publisher introduced ad quality controls to address accidental clicks and uninstall rates. "
   "CTR decreased while retention improved and ad revenue grew.")
S=("Example Games operates Example Racer, a multiplayer racing game with ads. "
   "The publisher integrated a new mediation partner. "
   "Overall eCPM increased 37%. Peak season eCPM increased 50%.")

class QualitySeason(unittest.TestCase):
    def test_quality_completed(self):
        self.assertEqual(scoped_revenue_route(fx.row(Q),fx.APP),QUALITY)
        self.assertIn("unintended clicks",action_candidates(fx.row(Q),fx.APP)[0][3])
        for modified in (Q.replace("introduced","planned"),Q.replace("accidental clicks","ordinary clicks"),Q.replace("CTR decreased","CTR increased"),Q.replace("uninstall rates","conversion rates").replace("retention improved","conversion improved")):
            self.assertIsNone(scoped_revenue_route(fx.row(modified),fx.APP),modified)
    def test_season_completed(self):
        self.assertEqual(scoped_revenue_route(fx.row(S),fx.APP),SEASON)
        for modified in (S.replace("integrated","planned to integrate"),S.replace("Peak season eCPM","Peak season installs"),S.replace("Overall eCPM","Overall ad revenue"),S.replace("50%","substantially")):
            self.assertIsNone(scoped_revenue_route(fx.row(modified),fx.APP),modified)
        self.assertNotIn("50%",action_candidates(fx.row(S),fx.APP)[0][2])
    def test_exact_scope(self):
        for body in (Q,S):
            self.assertIsNone(scoped_revenue_route(fx.row(body,exact_app=False),fx.APP))
            self.assertIsNone(scoped_revenue_route(fx.row(body,read_mode="search preview"),fx.APP))
            self.assertIsNone(scoped_revenue_route(fx.row(body),"Different App"))
    def test_mock_research_and_ui(self):
        for body,angle,word in ((Q,QUALITY,"creative"),(S,SEASON,"peak")):
            with patch.object(fx,"BODY",body),patch.object(fx,"TITLE","Example Racer improves ad monetization"):
                result=fx.replay()
            self.assertEqual(result["recommendation"]["angle"],angle,result["recommendation"])
            self.assertTrue(any(e.get("exact_app") and e.get("monetization") for e in result["evidence"]))
            from streamlit.testing.v1 import AppTest
            with patch.dict(os.environ,{"PUBLISHER_SIGNAL_PUBLIC_QA":"1"}),patch.object(Desk,"research",return_value=result),patch("qa_budget.PUBLIC_BUDGET",PublicBudget(gap=0)):
                at=AppTest.from_file("streamlit_app.py").run(timeout=30)
                next(w for w in at.text_input if w.label.startswith("Android package")).set_value(fx.PKG)
                next(w for w in at.button if w.label=="Research").click().run(timeout=30)
                self.assertFalse(at.exception)
                opener=next(w for w in at.text_area if w.label=="LinkedIn opener (draft only)").value
                self.assertIn(word,opener)
                self.assertLessEqual(len(opener),300)
                self.assertNotIn("50%",opener)
