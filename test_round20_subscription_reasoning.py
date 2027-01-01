"""Publicly documented subscription choices, not an IAP badge inference."""
import json,os,unittest
from unittest.mock import patch
from revenue_model import paid_ad_plan,plan_for_identity
from signal_engine import Desk, exact_listing, store_signals
from pitch import ranked_suggest
from public_google import GooglePublic
from analyze_outreach import format_drafts

# Independent verification: Google Play exact store, updated 1 Dec 2026;
# Hulu's own April 2026 ads guide and Nov 2026 plans page confirm subscription
# choices. Fixtures paraphrase the public facts, including recurring billing.
PKG="com.hulu.plus"
APP="Hulu: Stream TV shows & movies"
OWNER="Disney"
STORE="https://play.google.com/store/apps/details?id="+PKG
DESCRIPTION="Watch streaming movies, TV shows and series. Hulu (With Ads) provides the streaming library. Hulu (No Ads) offers ad-free viewing and downloads. Payment automatically renews at the end of the subscription month."
ANGLE="Paid ad-supported plan yield"
OTHER="https://play.google.com/store/apps/details?id=app.subqora"
SUBQORA="Subqora is a subscription tracker and bill reminder. Track your subscriptions, including Hulu (With Ads) and Hulu (No Ads). Subqora is free with ads and Pro removes ads for a monthly subscription fee."

class SubscriptionReasoning(unittest.TestCase):
    def test_actual_paid_choices_vs_free_proxy_and_unrelated_plan_names(self):
        plan=paid_ad_plan(DESCRIPTION,APP,STORE,"page text")
        self.assertEqual(plan["kind"],"paid_ad_supported_and_ad_free_plans")
        for invalid in (DESCRIPTION.replace("Payment automatically renews at the end of the subscription month.",""),DESCRIPTION+" A free ad-supported plan is available.", "Coming soon: "+DESCRIPTION, DESCRIPTION.replace("Hulu (With Ads) provides","Previously Hulu (With Ads) provided"), "Similar apps\n"+DESCRIPTION,"Ratings and reviews\n"+DESCRIPTION):
            self.assertIsNone(paid_ad_plan(invalid,APP,STORE,"page text"))
        self.assertIsNone(paid_ad_plan(SUBQORA,"Subqora: Subscription Tracker",OTHER,"page text"))
        self.assertIsNone(paid_ad_plan(DESCRIPTION,APP,STORE,"search preview"))
    def test_direct_store_current_model_and_no_iap_badge(self):
        def fetch(url):
            if url.endswith("robots.txt"):return b"User-agent: *\nAllow: /store"
            ld=dict(**{"@type":"SoftwareApplication"},operatingSystem="ANDROID",url=STORE,name=APP,author={"name":OWNER},description=DESCRIPTION)
            return ('<script type="application/ld+json">'+json.dumps(ld)+'</script><p>Contains ads</p><h2>About this app</h2><p>'+DESCRIPTION+'</p><h2>Ratings and reviews</h2>').encode()
        class G(GooglePublic):
            def cases(self,identity):return []
        with patch("signal_engine.signals",return_value=None),patch("public_partner.HUBS",[]):
            r=Desk(lambda:object(),google_factory=lambda:G(fetch)).research(PKG,deep=True,economical=True,source_only=True)
        d=r["recommendation"]
        self.assertEqual(d["angle"],ANGLE,str(r)); self.assertFalse(r["identity"]["iap_disclosed"])
        self.assertIn("paid ad-supported",d["linkedin_opener"])
        self.assertNotIn("free-tier",d["linkedin_opener"])
        self.assertIn("total revenue per subscriber",format_drafts(r)["email"])
        self.assertIn("cancellation",d["decision"]["validation"])
    def test_actual_general_lane_preview_rejected_and_full_read_preserved(self):
        listing="[Disney](https://play.google.com/store/apps/dev?id=123)\nContains ads\n## About this app\n"+DESCRIPTION
        row=dict(url=STORE,title=APP,_text=listing,read_mode="search preview")
        self.assertIsNone(exact_listing([row],PKG)["paid_ad_plan"])
        class C:
            def fetch(self,*a,**k):return {"results":[dict(url=STORE,title=APP,full_content=listing)]}
            def search(self,*a,**k):return {"results":[]}
            def fetch_articles(self,*a,**k):return {"results":[]}
        with patch("signal_engine.signals",return_value=None):
            r=Desk(C).research(PKG,deep=True,economical=True)
        self.assertEqual(r["recommendation"]["angle"],ANGLE)
    def test_wrong_identity_and_iap_model_does_not_override_paid_choice(self):
        i=dict(app=APP,publisher=OWNER,source=STORE,store_id=PKG,ads_disclosed=True,**store_signals(DESCRIPTION))
        i["paid_ad_plan"]=paid_ad_plan(DESCRIPTION,APP,STORE,"page text")
        i["ad_free_premium_source"]="https://help.hulu.com/article/hulu-ads-on-hulu"
        report={"source":"https://example.com/provider","summaries":{"summary":{"ad_supported":True,"market_status":"PUBLISHED","metrics":{"Estimated monthly ad revenue (USD)":10000,"Estimated monthly IAP revenue (USD)":0,"Estimated monthly active users":30000}}}}
        d=ranked_suggest(i,[],report)
        self.assertEqual(d["angle"],ANGLE);self.assertNotIn("Free-tier yield while protecting the premium plan",[o["angle"] for o in d["alternatives"]])
        self.assertNotIn("Ad-led revenue efficiency",[o["angle"] for o in d["alternatives"]])
        i["paid_ad_plan"]["source"]=OTHER;self.assertIsNone(plan_for_identity(i));self.assertNotEqual(ranked_suggest(i,[],report)["angle"],ANGLE)
    def test_subscription_description_is_ad_disclosure_without_badge_or_model_agreement(self):
        i=dict(app=APP,publisher=OWNER,source=STORE,store_id=PKG,ads_disclosed=False,**store_signals(DESCRIPTION))
        i["paid_ad_plan"]=paid_ad_plan(DESCRIPTION,APP,STORE,"page text")
        report={"source":"https://example.com/provider","summaries":{"summary":{"ad_supported":False,"market_status":"PUBLISHED","metrics":{"Estimated monthly active users":30000,"Estimated monthly ad revenue (USD)":900000}}}}
        d=ranked_suggest(i,[],report)
        self.assertEqual(d["angle"],ANGLE)
        self.assertIn("conflicts",d["decision"]["source_conflicts"][0])
        self.assertNotIn("900000",str(d))
    def test_stronger_exact_current_objective_and_specific_historical_case_keep_guard(self):
        from datetime import date,timedelta
        # Synthetic conflict fixtures, not asserted facts about Hulu.
        app="Example Stream"
        package="com.example.stream"
        url="https://play.google.com/store/apps/details?id="+package
        description=DESCRIPTION.replace("Hulu",app)
        identity=dict(app=app,publisher="Example Studio",source=url,store_id=package,ads_disclosed=True,
                      website_links=[{"role":"website","url":"https://example.com"}],**store_signals(description))
        identity["paid_ad_plan"]=paid_ad_plan(description,app,url,"page text")
        case=dict(scope=app,exact_app=True,first_party=True,partner_case=False,source="https://example.com/news",
                  monetization=True,acquisition=False,date=date.today().isoformat(),read_mode="page text")
        current=dict(case,_text="Example Stream's current priority is improving ad load time and fill rates.")
        d=ranked_suggest(identity,[current])
        self.assertEqual(d["objective"]["family"],"performance")
        self.assertIn("lightweight",d["linkedin_opener"])
        self.assertIn("ad-free entitlements",d["linkedin_opener"])
        self.assertIn("ad load time",d["decision"]["validation"])
        self.assertIn("total revenue per subscriber",d["decision"]["validation"])
        self.assertIn(ANGLE,[o["angle"] for o in d["alternatives"]])
        purchase=dict(case,_text="Example Stream's current priority is protecting subscription conversion while increasing ad revenue.")
        p=ranked_suggest(identity,[purchase])
        self.assertEqual(p["objective"]["family"],"purchase")
        self.assertIn("eligible paid ad-supported inventory",p["linkedin_opener"])
        self.assertNotIn("free-tier",p["linkedin_opener"])
        # Specific completed historical inventory action still outranks fallback.
        history=dict(case,partner_case=True,first_party=False,date=(date.today()-timedelta(days=500)).isoformat(),
                     _text="Example Stream introduced native demand into existing banner slots to improve auction competition and ad revenue.")
        h=ranked_suggest(identity,[history])
        self.assertNotEqual(h["angle"],ANGLE,str(h))
        self.assertIn("native",h["angle"].lower())
        self.assertIn("ad-free entitlements",h["decision"]["validation"])
    def test_actual_streamlit_entry(self):
        from streamlit.testing.v1 import AppTest
        from qa_budget import PublicBudget
        i=dict(app=APP,publisher=OWNER,source=STORE,store_id=PKG,ads_disclosed=True,**store_signals(DESCRIPTION))
        i["paid_ad_plan"]=paid_ad_plan(DESCRIPTION,APP,STORE,"page text")
        d=ranked_suggest(i,[]);r=dict(input=PKG,identity=i,recommendation=d,pitch=d["opener"],errors=[],evidence=[],searches=0,elapsed_sec=0)
        with patch.dict(os.environ,{"PUBLISHER_SIGNAL_PUBLIC_QA":"1"}),patch("signal_engine.Desk.research",return_value=r),patch("qa_budget.PUBLIC_BUDGET",PublicBudget(gap=0)):
            at=AppTest.from_file("streamlit_app.py").run(timeout=30)
            next(w for w in at.text_input if w.label.startswith("Android package")).set_value(PKG)
            next(w for w in at.button if w.label=="Research").click().run(timeout=30)
            self.assertFalse(at.exception)
            self.assertIn("paid ad-supported",next(w for w in at.text_area if w.label=="LinkedIn opener (draft only)").value)
            self.assertIn("total revenue per subscriber",next(w for w in at.text_area if w.label=="Detailed draft").value)
