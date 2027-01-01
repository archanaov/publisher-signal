import unittest
from unittest.mock import patch
from public_google import GooglePublic
from signal_engine import Desk
from case_actions import action_candidates

PKG="com.duolingo"
APP="Duolingo: Learn Languages"
OWNER="Duolingo"
STORE="https://play.google.com/store/apps/details?id="+PKG
CASE="https://admob.google.com/home/resources/duolingo-partners-with-admob-to-optimize-mediation-strategy-and-increase-ads-revenue-by-seventy-percent/"
TITLE="Duolingo partners with AdMob to optimize mediation strategy"
ANGLE="Historical controlled rewarded auction experiment"
# Paraphrased primary case, not copied article or claimed current stack.
BODY=("Duolingo is a free language learning app that began monetizing with native ads in 2015. "
      "The team introduced rewarded ads in 2017 for extra lives or gems, guarding the free learning experience. "
      "They tested bidding first on their optimized rewarded video placements, which had three networks and CPM floors. "
      "Traffic was randomly split; the experimental group used bidding mediation while the control group used waterfall mediation. "
      "After three weeks, ARPDAU and revenue increased. The case also describes later growth in rewarded engagement. "
      "Their stated goal was preserving free high-quality education while becoming profitable.")
IDENTITY=dict(app=APP,publisher=OWNER,store_id=PKG,source=STORE,ads_disclosed=True,iap_disclosed=True,category="Education")
def row(url,title,body):return dict(url=url,title=title,full_content=body,excerpts=[body])
class ControlledAuctionTests(unittest.TestCase):
    def test_complete_desk_controlled_auction_case(self):
        class G(GooglePublic):
            def listing(self,ident):return dict(IDENTITY)
            def cases(self,identity):return []
        class Client:
            def search(self,*args,**kwargs):return {"results":[row(CASE,TITLE,BODY)]}
            def fetch(self,*args,**kwargs):return {"results":[row(STORE,APP+" - Google Play","Duolingo\nContains ads\nIn-app purchases\nLearn languages with bite-sized lessons. Super Duolingo offers no ads.")]}
            def fetch_articles(self,urls,objective):return {"results":[row(CASE,TITLE,BODY) for x in urls if x==CASE]}
        with patch("public_partner.HUBS",[]),patch("signal_engine.signals",return_value=None):
            r=Desk(lambda:Client(),google_factory=lambda:G(fetch=lambda u:b"")).research(PKG,deep=True,economical=True)
        self.assertEqual(r["recommendation"]["angle"],ANGLE,str(r["recommendation"]))
        self.assertIn(CASE,r["recommendation"]["sources"])
        v=r["recommendation"]["decision"]["validation"]
        self.assertIn("Randomly split",v)
        self.assertIn("exclude ad-free users",v)
        self.assertIn("core-task completion",v)
        self.assertIn("sensitive data",v)
        self.assertIn("previously",r["recommendation"]["linkedin_opener"])
        self.assertNotIn("currently using",r["recommendation"]["linkedin_opener"])
        self.assertIn("brand, agency and programmatic demand",r["recommendation"]["linkedin_opener"])
        from analyze_outreach import format_drafts
        draft=format_drafts(r)
        self.assertIn("randomly split eligible traffic",draft["email"])
        self.assertNotIn("randomly split eligible traffic",draft["linkedin"])
    def test_requires_completed_comparable_rewarded_experiment(self):
        case=dict(source=CASE,exact_app=True,monetization=True,read_mode="page text")
        self.assertIn(ANGLE,[x[0] for x in action_candidates(dict(case,_text=BODY),APP)])
        for invalid in (BODY.replace("tested bidding","plan to test bidding"),BODY.replace("randomly split","divided"),
                        BODY.replace("control group used waterfall","control group used bidding"),
                        BODY.replace("control group used waterfall","control group did not use waterfall"),
                        BODY.replace("experimental group used bidding","experimental group never used bidding"),
                        BODY.replace("They tested bidding","Another app was discussed. They tested bidding")):
            self.assertNotIn(ANGLE,[x[0] for x in action_candidates(dict(case,_text=invalid),APP)])
        for delta in (dict(exact_app=False),dict(read_mode="snippet"),dict(context_only=True)):
            self.assertNotIn(ANGLE,[x[0] for x in action_candidates(dict(case,_text=BODY)|delta,APP)])
