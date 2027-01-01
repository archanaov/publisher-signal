import unittest
from unittest.mock import patch
from case_actions import action_candidates
from signal_engine import Desk
A="Extreme Car Driving Simulator"
OWNER="AxesInMotion Racing"
ID="com.aim.racing"
STORE="https://play.google.com/store/apps/details?id="+ID
BANNER="https://admob.google.com/home/resources/axesin-motion-revs-up-ad-revenue-by-180-percentage-with-adaptive-banners/"
REWARD="https://admob.google.com/home/resources/axes-in-motion-boosts-rewarded-video-revenue-by-20-percentage-with-data-driven-optimization/"
# Paraphrased from independently read public case text and Play listing.
B="AxesInMotion develops the open-world racing game Extreme Car Driving Simulator. The team decided to adopt adaptive banners. The format adjusts to different screen sizes and device orientations. Banner ad revenue increased; click-through rates increased. Publisher results 2024."
R="AxesInMotion develops Extreme Car Driving Simulator, an open-world racing game. The team ran A/B tests of different reward amounts for rewarded video ads and completion. Rewarded video ad revenue increased, more users were watching rewarded videos and impressions per daily active user grew. Publisher results 2024."
class FormatEconomics(unittest.TestCase):
    def test_complete_collector_two_competing_cases(self):
        def row(u,t,b):return dict(url=u,title=t,excerpts=[b],full_content=b)
        rows=[row(REWARD,"AxesInMotion rewarded video optimization",R),row(BANNER,"AxesInMotion adaptive banners",B)]
        class Client:
            def search(self,objective,queries):
                if "exact official Google Play" in objective:return {"results":[row(STORE,A+" - Apps on Google Play",f"[{OWNER}](https://play.google.com/store/apps/dev?id=7842996855899014066)\nContains ads\nIn-app purchases\nOpen world car racing simulator.")]}
                return {"results":rows}
            def fetch_articles(self,urls,objective):return {"results":[x for x in rows if x["url"] in urls]}
        with patch("signal_engine.signals",return_value=None):
            r=Desk(lambda:Client()).research(ID,deep=True)
        p=r["recommendation"]
        self.assertEqual(p["angle"],"Historical responsive banner geometry",r["evidence"])
        self.assertEqual(p["source"],BANNER)
        self.assertIn("Historical reward economy experiment",[x["angle"] for x in p["alternatives"]])
        self.assertIn("orientations",p["decision"]["validation"])
        self.assertIn("layout",p["linkedin_opener"])
        comp=next(x for x in p["decision"]["competing_strategies"] if x["angle"]=="Historical reward economy experiment")
        self.assertIn("layout and refresh policy",comp["reason"])
        self.assertIn("reward amount, eligibility and frequency",comp["reason"])
        self.assertNotIn("180%",p["linkedin_opener"])
    def test_candidates_not_proposals_or_cross_app(self):
        c=dict(source=BANNER,exact_app=True,monetization=True,read_mode="page text",_text=B)
        self.assertIn("Historical responsive banner geometry",[x[0] for x in action_candidates(c,A)])
        for row in [dict(c,_text=B.replace("decided to adopt","plans to adopt")),dict(c,context_only=True),dict(c,exact_app=False),dict(c,_text=B.replace("screen sizes and device orientations","colors"))]:
            self.assertNotIn("Historical responsive banner geometry",[x[0] for x in action_candidates(row,A)])
        self.assertIn("Historical reward economy experiment",[x[0] for x in action_candidates(dict(c,_text=R),A)])
        self.assertNotIn("Historical reward economy experiment",[x[0] for x in action_candidates(dict(c,_text=R.replace("ran A/B tests","plans A/B tests")),A)])
