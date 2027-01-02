import unittest,os
from unittest.mock import patch
from datetime import date
from case_actions import action_candidates
from store_review_reasoning import review_evidence
from test_round27_reward_cohort import research,OBS,NET
from signal_engine import Desk
from public_google import GooglePublic

PKG="com.netmarble.nanagb"
STORE="https://play.google.com/store/apps/details?id="+PKG
APP="The Seven Deadly Sins"
TITLE="Netmarble triples user retention with rewarded video ads"
BODY=("Netmarble publishes several games including [Other RPG](https://play.google.com/store/apps/details?id=com.example.other) and "
      "[Seven Deadly Sins]("+STORE+"). Netmarble launched rewarded ads in its hardcore title, Seven Deadly Sins, alongside IAP. "
      "Initially, the team placed ads in a virtual mailbox where players receive items. They adjusted placements based on feedback and tracked purchase conversion. "
      "The team rolled out AdMob rewarded ads for all players on Seven Deadly Sins. "
      "Users who opted in to watching rewarded ads had 3x higher retention rates than those who didn’t opt in. "
      "AdMob eCPM was above the game average; provider impressions accounted for 42% of all rewarded ad impressions.")
CASE=dict(source=NET,title=TITLE,_text=BODY,exact_app=True,monetization=True,partner_case=True,read_mode="page text")
class HistoricalPlacementScope(unittest.TestCase):
    def test_observational_placement(self):
        c=next(x for x in action_candidates(CASE,APP) if x[0]==OBS)
        self.assertIn("item collection",c[2])
        self.assertIn("selection bias",c[1])
        self.assertIn("share, not incremental growth",c[1])
        self.assertNotIn("42%",c[2])
        altered=BODY.replace("placed ads in a virtual mailbox where players receive items","planned to place ads in a virtual mailbox where players receive items")
        c=next(x for x in action_candidates(dict(CASE,_text=altered),APP) if x[0]==OBS)
        self.assertNotIn("item collection",c[2])
        self.assertNotIn(OBS,[x[0] for x in action_candidates(dict(CASE,_text=BODY.replace("than those who didn’t opt in","than the randomly assigned control group")),APP)])
    def test_external_reviews(self):
        def page(a,b):
            return f"Ratings and reviews\nDecember 22, 2026\n{a}\nDecember 23, 2026\n{b}\nSee all reviews"
        outside=page("Too many ads for this game!","Too many ads on other apps for this game.")
        self.assertFalse(review_evidence(outside,"Netmarble",STORE,today=date(2027,1,2)))
        inside=page("Too many ads. Ads after every click in this game.","Too many ads every tap in the game.")
        self.assertEqual(review_evidence(inside,"Netmarble",STORE,today=date(2027,1,2))[0]["family"],"frequency")
        mixed=page("Too many ads for this game on other apps. Ads after every click in this game.","Too many ads on social media. Constant ads in this game.")
        self.assertEqual(review_evidence(mixed,"Netmarble",STORE,today=date(2027,1,2))[0]["family"],"frequency")
    def test_actual_research(self):
        identity=dict(app=APP,publisher="Netmarble",store_id=PKG,source=STORE,ads_disclosed=True,iap_disclosed=True,category="Role Playing")
        def row(u,t,b):return dict(url=u,title=t,full_content=b,excerpts=[b])
        class G(GooglePublic):
            def listing(self,ident):return dict(identity)
            def cases(self,ident):return []
        class Client:
            def search(self,*a,**k):return {"results":[row(NET,TITLE,BODY)]}
            def fetch(self,*a,**k):return {"results":[row(STORE,APP+" - Google Play","Netmarble\nContains ads\nIn-app purchases\nRole Playing.")]}
            def fetch_articles(self,urls,objective):return {"results":[row(NET,TITLE,BODY) for u in urls if u==NET]}
        with patch("public_partner.HUBS",[]),patch("signal_engine.signals",return_value=None):
            r=Desk(lambda:Client(),google_factory=lambda:G(fetch=lambda u:b"")).research(PKG,deep=True,economical=True)
        self.assertEqual(r["recommendation"]["angle"],OBS,r["evidence"])
        from streamlit.testing.v1 import AppTest
        from qa_budget import PublicBudget
        with patch.dict(os.environ,{"PUBLISHER_SIGNAL_PUBLIC_QA":"1"}),patch("signal_engine.Desk.research",return_value=r),patch("qa_budget.PUBLIC_BUDGET",PublicBudget(gap=0)):
            at=AppTest.from_file("streamlit_app.py").run(timeout=30)
            next(w for w in at.text_input if w.label.startswith("Android package")).set_value(PKG)
            next(w for w in at.button if w.label=="Research").click().run(timeout=30)
            self.assertFalse(at.exception)
            opener=next(w for w in at.text_area if w.label=="LinkedIn opener (draft only)").value
            self.assertIn("item collection",opener)
            self.assertNotIn("42%",opener)
