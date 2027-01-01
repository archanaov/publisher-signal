"""An independently checked case with a different store / company brand.
Paraphrased public source in network-disabled replays; no live API calls."""
import unittest
from unittest.mock import patch
from public_google import GooglePublic,SITEMAP,linked_app_outcome, linked_case_lead
from signal_engine import Desk
from pitch import ranked_suggest
from case_actions import action_candidates
from analyze_outreach import format_drafts
PKG="co.apps.aprov"
APP="Aprov: Credit Cards Compare"
OWNER="ROCKET MEDIA"
STORE="https://play.google.com/store/apps/details?hl=en_US&id="+PKG
CASE="https://admob.google.com/home/resources/rocket-group-powers-a-profitable-growth-flywheel-with-hybrid-mediation-in-google-admob/"
TITLE="Rocket Group powers a profitable growth flywheel with hybrid mediation in Google AdMob"
ANGLE="Historical quality-controlled auction expansion"
BODY=("Rocket Group operates a portfolio of finance and utility products in Brazil. "
      "Previous experiments struggled to meet its creative quality standards. "
      "The team implemented hybrid mediation with automated bidding and waterfall pricing. "
      "Rocket Group used its waterfall setup exclusively for Google demand; the hybrid auction included three selected third-party bidders. "
      "The company first tested the hybrid setup in a single mediation group before wider deployment. "
      "It filtered out unwanted ad creatives using a review interface to protect brand safety. "
      "The strategy drove 209% growth in daily earnings over six months for its flagship app [Aprov]("+STORE+"). "
      "Its eCPM increased 92% during the same period. AdMob reporting data 2026. Results differ by implementation and market.")
IDENTITY=dict(app=APP,publisher=OWNER,store_id=PKG,source=STORE,ads_disclosed=True,iap_disclosed=False,category="Finance")
def row(url,title,body):return dict(url=url,title=title,full_content=body,excerpts=[body])

class LinkedAppQualityTests(unittest.TestCase):
    def test_exact_store_link_local_outcome_not_fuzzy_owner(self):
        self.assertTrue(linked_app_outcome(IDENTITY,BODY))
        for invalid in (BODY.replace(PKG,"app.aprov.cards"),BODY.replace("[Aprov]","[Another App]"),
                        BODY.replace("drove 209% growth in daily earnings over six months for its flagship app","planned to explore advertising in the app"),
                        BODY.replace("[Aprov]("+STORE+")","Aprov. Related app: [Aprov]("+STORE+")"),
                        BODY+" [Other](https://play.google.com/store/apps/details?id=com.another.app)",
                        BODY.replace("[Aprov]("+STORE+")","[Aprov](https://play.google.com.evil.org/store/apps/details?id="+PKG+")")):
            self.assertFalse(linked_app_outcome(IDENTITY,invalid),invalid)
        self.assertFalse(linked_app_outcome(dict(IDENTITY,store_id="6740629250"),BODY))
        self.assertTrue(linked_case_lead(IDENTITY,TITLE,BODY))
    def test_direct_vendor_sitemap_and_actual_reader(self):
        article=BODY.replace("[Aprov]("+STORE+")",f'<a href="{STORE.replace("&","&amp;")}">Aprov</a>')
        def fetch(u):
            if u.endswith("robots.txt"):return ("User-agent: *\nAllow: /home\nSitemap: "+SITEMAP).encode()
            if u==SITEMAP:return ('<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>'+CASE+'</loc></url></urlset>').encode()
            if u==CASE:return ("<title>"+TITLE+"</title><main><p>"+article+"</p></main>").encode()
            raise AssertionError(u)
        evidence=GooglePublic(fetch).cases(IDENTITY)
        self.assertEqual(len(evidence),1)
        self.assertTrue(evidence[0]["linked_app_outcome"])
        self.assertTrue(evidence[0]["outcome_only_scope"])
        rec=ranked_suggest(IDENTITY,evidence)
        self.assertEqual(rec["angle"],ANGLE,str(rec))
        self.assertIn("approved buying routes",rec["linkedin_opener"])
        self.assertIn("without using sensitive financial data",rec["linkedin_opener"])
        self.assertNotIn("waterfall partner",rec["linkedin_opener"])
        self.assertNotIn("209%",rec["linkedin_opener"])
        self.assertIn("creative rejection",rec["decision"]["validation"])
        self.assertIn("reserved route",rec["decision"]["validation"])
    def test_full_desk_collector_replay_general_search_route(self):
        class G(GooglePublic):
            def listing(self,ident):return dict(IDENTITY)
            def cases(self,identity):return []
        class Client:
            def search(self,*a,**k):return {"results":[row(CASE,TITLE,BODY)]}
            def fetch(self,*a,**k):return {"results":[row(STORE,APP+" - Google Play","ROCKET MEDIA\nContains ads\nCompare credit cards and personal loans.")]}
            def fetch_articles(self,urls,objective):return {"results":[row(CASE,TITLE,BODY) for x in urls if x==CASE]}
        with patch("public_partner.HUBS",[]),patch("signal_engine.signals",return_value=None):
            r=Desk(lambda:Client(),google_factory=lambda:G(fetch=lambda u:b"")).research(PKG,deep=True,economical=True)
        self.assertEqual(r["recommendation"]["angle"],ANGLE,str(r))
        self.assertIn(CASE,r["recommendation"]["sources"])
        drafts=format_drafts(r)
        self.assertIn("creative rejection",drafts["email"])
        self.assertNotIn("creative rejection",drafts["linkedin"])
        self.assertIn("creative quality",drafts["subject"])
    def test_independent_holdout_link_requires_measured_app_outcome_not_related_reference(self):
        # A second, synthetic publisher and exact numeric iOS identity: the
        # method is identifier-based rather than tied to Aprov / Rocket.
        other=dict(app="Garden Diary: Plant Care",publisher="New Operator",store_id="1234567890")
        valid="The earlier test improved ad revenue by 14% for its primary app [Garden Diary](https://apps.apple.com/gb/app/garden-diary/id1234567890)."
        self.assertTrue(linked_app_outcome(other,valid))
        self.assertFalse(linked_app_outcome(other,valid.replace("1234567890","1234567891")))
        self.assertFalse(linked_app_outcome(other,"The earlier test improved ad revenue by 14%.\nRelated resources\n"+valid))
        self.assertFalse(linked_app_outcome(other,valid.replace("improved","would improve")))
    def test_outcome_only_scope_does_not_assign_portfolio_format(self):
        e=dict(source=CASE,scope=APP,exact_app=True,monetization=True,partner_case=True,acquisition=False,date=None,read_mode="page text",outcome_only_scope=True,
               _text="The studio implemented rewarded ads to unlock episodes. These ads drove revenue growth. The company reports a historical ad yield result for its flagship app.")
        rec=ranked_suggest(IDENTITY,[e]);self.assertEqual(rec["angle"],"Historical linked-app ad outcome")
        self.assertNotIn("rewarded",rec["linkedin_opener"].lower())
    def test_quality_strategy_requires_executed_route_and_controls(self):
        base=dict(source=CASE,exact_app=True,monetization=True,partner_case=True,read_mode="page text")
        self.assertIn(ANGLE,[x[0] for x in action_candidates(dict(base,_text=BODY),APP)])
        for invalid in (BODY.replace("used its waterfall setup exclusively","planned to use waterfall exclusively"),
                        BODY.replace("filtered out unwanted ad creatives","planned to filter unwanted ad creatives"),
                        BODY.replace("first tested the hybrid setup","will test the hybrid setup"),
                        BODY.replace("drove 209% growth in daily earnings","planned to improve daily earnings").replace("Its eCPM increased 92% during the same period.",""),
                        BODY+" A different app used this setup."):
            self.assertNotIn(ANGLE,[x[0] for x in action_candidates(dict(base,_text=invalid),APP)])
        for delta in (dict(exact_app=False),dict(read_mode="search preview"),dict(context_only=True),dict(partner_case=False)):
            self.assertNotIn(ANGLE,[x[0] for x in action_candidates(dict(base,_text=BODY)|delta,APP)])
