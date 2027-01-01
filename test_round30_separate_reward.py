"""Independent historical case replay; synthetic paraphrases, no network."""
import unittest,os
from unittest.mock import patch
from pitch import ranked_suggest,strategic_case_hooks
import test_round28_offerwall as prior
from public_google import GooglePublic
from signal_engine import Desk
URL="https://unity.com/resources/pocketfm"
TITLE="Pocket FM monetized non-paying users with ads and offerwall"
BODY=("Pocket FM Corp operates its audiobook app Pocket FM. Pocket FM previously depended on IAP revenue. "
      "The team first implemented rewarded video ads. They decided to show ads only after 30 days of no in-app purchase activity. "
      "The team subsequently implemented the offerwall. Combined hybrid monetization increased overall revenue and retention. "
      "Regular waterfall reviews identified missing bidders. The team A/B tested adding new networks to increase auction competition.")
CASE=dict(prior.CASE,source=URL,title=TITLE,date="2024-02-29",_text=BODY)
ANGLE="Historical separate rewarded-video auction test"
PORTFOLIO_URL="https://advertising.inmobi.com/case-study/pocket-fm-x-inmobi-advertising-scale-app-monetization-with-high-impact-ad-experiences"
PORTFOLIO_TITLE="Pocket FM scales app monetization with high-impact ad experiences"
PORTFOLIO_BODY=("Pocket FM partnered with an SDK-driven monetization approach across its app portfolio. "
                "The team activated banner, interstitial and rewarded video formats to preserve listening. "
                "Pocket FM achieved monetization growth across its app portfolio. "
                "Interstitial eCPM increased and fill rates improved in the overall portfolio.")
PORTFOLIO=dict(CASE,source=PORTFOLIO_URL,title=PORTFOLIO_TITLE,_text=PORTFOLIO_BODY,verified_format_scope=True)
def research():
    def row(u,t,b):return dict(url=u,title=t,full_content=b,excerpts=[b])
    cases=[row(URL,TITLE,BODY),row(prior.URL,prior.TITLE,prior.BODY),row(PORTFOLIO_URL,PORTFOLIO_TITLE,PORTFOLIO_BODY)]
    class G(GooglePublic):
        def listing(self,ident):return dict(prior.IDENT)
        def cases(self,ident):return []
    class Client:
        def search(self,*a,**kw):return {"results":cases}
        def fetch(self,*a,**kw):return {"results":[row(prior.STORE,prior.APP+" - Google Play","PocketFM\\nContains ads\\nIn-app purchases\\nApp listing.")]}
        def fetch_articles(self,urls,objective):return {"results":[x for x in cases if x["url"] in urls]}
    with patch("public_partner.HUBS",[]),patch("signal_engine.signals",return_value=None):
        return Desk(lambda:Client(),google_factory=lambda:G(fetch=lambda u:b"")).research(prior.PKG,deep=True,economical=True)
class SeparateRewardTest(unittest.TestCase):
    def test_rank(self):
        r=ranked_suggest(prior.IDENT,[prior.CASE,CASE,PORTFOLIO])
        self.assertEqual(r["angle"],ANGLE,r)
        self.assertIn("same reward and eligibility",r["linkedin_opener"])
        self.assertIn("paid access",r["linkedin_opener"])
        self.assertIn("not an isolated",r["decision"]["validation"])
        self.assertNotIn("20%",r["linkedin_opener"])
    def test_guard(self):
        for change in (BODY.replace("implemented rewarded","planned rewarded"),BODY.replace("after 30 days of no in-app purchase activity","at every session"),BODY.replace("A/B tested adding","suggested adding"),BODY.replace("implemented the offerwall","planned the offerwall")):
            self.assertNotIn(ANGLE,[x[0] for x in strategic_case_hooks(dict(CASE,_text=change),prior.APP,prior.IDENT)])
        self.assertNotIn(ANGLE,[x[0] for x in strategic_case_hooks(dict(CASE,exact_app=False),prior.APP,prior.IDENT)])
    def test_collector(self):
        r=research()
        self.assertEqual(r["recommendation"]["angle"],ANGLE,r["recommendation"])
        portfolio=next(x for x in r["evidence"] if x["source"]==PORTFOLIO_URL)
        self.assertFalse(portfolio["exact_app"],portfolio)
        self.assertTrue(portfolio["monetization"],portfolio)
    def test_ui(self):
        from streamlit.testing.v1 import AppTest
        from qa_budget import PublicBudget
        r=research()
        with patch.dict(os.environ,{"PUBLISHER_SIGNAL_PUBLIC_QA":"1"}),patch("signal_engine.Desk.research",return_value=r),patch("qa_budget.PUBLIC_BUDGET",PublicBudget(gap=0)):
            at=AppTest.from_file("streamlit_app.py").run(timeout=30)
            next(w for w in at.text_input if w.label.startswith("Android package")).set_value(prior.PKG)
            next(w for w in at.button if w.label=="Research").click().run(timeout=30)
            self.assertFalse(at.exception)
            opener=next(w for w in at.text_area if w.label=="LinkedIn opener (draft only)").value
            self.assertIn("same reward and eligibility",opener)
            self.assertLessEqual(len(opener),300)
            for name in ("AppGoblin","InMobi","Digital Turbine","Unity","20%","15%"):
                self.assertNotIn(name,opener)
