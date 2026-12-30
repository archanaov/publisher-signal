import unittest,json
from pitch import ranked_suggest
from signal_engine import store_signals
from public_google import GooglePublic, verify_case_identity, SITEMAP

class StrategyDecisionTests(unittest.TestCase):
    def setUp(self):
        self.identity={"app":"Example Reader","publisher":"Example Company","source":"https://example.org/store","ads_disclosed":True,"iap_disclosed":True}
        self.case={"scope":"Example Reader","source":"https://example.org/case","exact_app":True,"date":"","monetization":True,"acquisition":False,"read_mode":"article extract"}
    def rank(self,body,identity=None,**kwargs):
        return ranked_suggest(identity or self.identity,[dict(self.case,_text=body,**kwargs)])
    def test_documented_auction_vs_bare_format(self):
        out=self.rank("Example Reader added rewarded video ads to improve ad revenue. The team chose a title to test AdMob bidding and compare its performance to traditional waterfall mediation. The results showed higher ARPU and improved revenue.")
        self.assertEqual(out["angle"],"Historical bidding and waterfall strategy")
        self.assertIn("comparing bidding and waterfall",out["linkedin_opener"])
        self.assertIn("net revenue per eligible ad request",out["decision"]["validation"])
        self.assertNotIn("still using AdMob",out["linkedin_opener"])
    def test_render_rate_vs_generic_auction(self):
        out=self.rank("Example Reader's team diagnosed slow ad requests and adjusted the refresh rate. These steps improved the in-app render rate and CPM. Ad revenue grew.")
        self.assertEqual(out["angle"],"Historical render-rate optimization")
        self.assertIn("render rate",out["linkedin_opener"])
        self.assertIn("lightweight",out["linkedin_opener"].lower())
        self.assertIn("ad load time",out["decision"]["validation"])
    def test_supply_path(self):
        out=self.rank("Example Reader implemented Open Bidding Direct Pay to streamline commercial supply paths. The results unlocked net new advertisers and increased eCPM through improved supply path optimization and transparency.")
        self.assertEqual(out["angle"],"Historical transparent supply-path strategy")
        self.assertIn("approved buying routes",out["linkedin_opener"])
        self.assertNotIn("TapMind can provide direct settlement",out["linkedin_opener"])
    def test_adaptive_banner(self):
        out=self.rank("Example Reader established an A/B test to evaluate adaptive banners against non-adaptive banners. Following the test, the publisher rolled out the format. Revenue improved and CPM increased.")
        self.assertEqual(out["angle"],"Historical adaptive banner rollout")
        self.assertIn("adaptive banners",out["linkedin_opener"])
    def test_privacy_safe_native_design_is_stronger_than_generic_auction(self):
        body="Example Reader used custom native ad formats to match the transaction flow. The publisher-provided identifiers supported privacy-safe use of first-party data. The advertising business uses bidding."
        out=self.rank(body)
        self.assertEqual(out["angle"],"Historical privacy-safe native strategy")
        self.assertIn("without using sensitive",out["linkedin_opener"])
    def test_unexecuted_auction_not_selected(self):
        out=self.rank("The team plans to test bidding and waterfall mediation to improve ARPU next year. The app already introduced rewarded ads to improve ad revenue.")
        self.assertNotEqual(out["angle"],"Historical bidding and waterfall strategy")
    def test_source_scope(self):
        out=self.rank("Example Reader implemented Open Bidding Direct Pay and improved supply path optimization and advertiser revenue.",exact_app=False)
        self.assertNotEqual(out["angle"],"Historical transparent supply-path strategy")
    def test_finance_no_ads_qualifies(self):
        i=dict(self.identity,**store_signals("Digital bank and wallet with a savings account. Send money and pay bills."),ads_disclosed=False)
        out=ranked_suggest(i,[])
        self.assertEqual(out["angle"],"Finance transaction flow: qualify ad inventory")
        self.assertEqual(out["level"],"qualification")
        self.assertIn("outside the core payment flow",out["linkedin_opener"])
        self.assertIn("sensitive account data",out["linkedin_opener"])
    def test_finance_existing_ads(self):
        i=dict(self.identity,**store_signals("Digital bank and wallet. Send money and pay bills. Contains ads."))
        out=ranked_suggest(i,[])
        self.assertEqual(out["angle"],"Finance transaction flow: compliant ad yield")
        self.assertIn("outside the payment flow",out["linkedin_opener"])
        self.assertIn("sensitive account data",out["linkedin_opener"])
    def test_health_guard_in_actual_case(self):
        i=dict(self.identity,**store_signals("Walking step counter with rewards. Earn gift cards for steps."))
        out=self.rank("Example Reader integrated an additional ad network and reported higher ad revenue. Interstitial eCPMs increased. The team plans to add rewarded video slots later.",i)
        self.assertEqual(out["angle"],"Historical interstitial yield")
        self.assertIn("without using sensitive health or activity data",out["linkedin_opener"])
        self.assertNotIn("rewarded video",out["linkedin_opener"])
    def test_result_year_is_not_publication_date(self):
        a=dict(self.case,_text="Example Reader implemented rewarded ads to increase ad revenue.")
        b=dict(self.case,source="https://example.org/newcase",result_year=2026,_text="Example Reader adjusted the refresh rate and improved render rate and CPM. Ad revenue grew.")
        out=ranked_suggest(self.identity,[a,b])
        self.assertEqual(out["source"],b["source"])

class SourceDiscoveryTests(unittest.TestCase):
    def test_exact_listing_visible_about_section_not_reviews(self):
        obj={"@type":"SoftwareApplication","operatingSystem":"ANDROID","url":"https://play.google.com/store/apps/details?id=demo.reader","name":"Example Reader","description":"A short store tagline.","author":{"name":"Example Company"}}
        def fetch(u):
            if u.endswith("robots.txt"):return b"User-agent: *\nAllow: /store/apps/details"
            return ("<script type='application/ld+json'>"+json.dumps(obj)+"</script><p>Contains ads</p><h2>About this app</h2><p>A digital bank and wallet to send money and pay bills. Manage savings.</p><h2>Ratings and reviews</h2><p>I use a walking step counter and earn rewards.</p>").encode()
        g=GooglePublic(fetch);g.feature_parser=store_signals
        i=g.listing("demo.reader")
        self.assertTrue(i["product_features"]["financial_transactions"])
        self.assertFalse(i["product_features"]["walking_rewards"])
    def test_descriptive_brand_case_identity_requires_current_publisher(self):
        i={"app":"Readerly Daily News","publisher":"Example Company","store_id":"com.example.readerly"}
        body="Readerly is Germany's largest sport site and app. Example Company operates Readerly."
        self.assertTrue(verify_case_identity("readerly daily news","example company",["readerly"],"Revenue growth for Readerly",body,i))
        self.assertFalse(verify_case_identity("readerly daily news","example company",["readerly"],"Revenue growth for Readerly",body.replace("Example Company","Other publisher"),i))
        self.assertFalse(verify_case_identity("readerly daily news","example company",["readerly"],"Revenue growth for Readerly 2",body,i))
    def test_hub_title_discovery_no_name_in_url(self):
        target="https://admob.google.com/home/resources/ten-x-revenue-growth/"
        def fetch(u):
            if u.endswith("robots.txt"):return ("User-agent: *\nAllow: /home\nSitemap: "+SITEMAP).encode()
            if u==SITEMAP:return ("<urlset xmlns='http://www.sitemaps.org/schemas/sitemap/0.9'><url><loc>"+target+"</loc></url></urlset>").encode()
            if u=="https://admob.google.com/home/resources/":
                return b'<main><a href="/home/resources/ten-x-revenue-growth/">Example Reader improves app revenue</a><a href="https://unrelated.example/home/resources/reader/">Example Reader</a></main>'
            if u==target:return ("<title>Example Reader improves app revenue</title><main>Example Reader added rewarded ads and improved ad revenue. "+("The Example Company publisher implemented ad mediation to improve yield. "*8)+"Publisher results 2026.</main>").encode()
            raise AssertionError(u)
        rows=GooglePublic(fetch).cases({"app":"Example Reader","publisher":"Example Company"})
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]["source"],target)
        self.assertEqual(rows[0]["result_year"],2026)
        self.assertEqual(rows[0]["date"],"")

    def test_prior_exact_case_cache_only_on_transient_failure(self):
        target="https://admob.google.com/home/resources/example-reader-rewarded/"
        cache={}
        state={"failure":None}
        def fetch(u):
            if u.endswith("robots.txt"):return ("User-agent: *\nAllow: /home\nSitemap: "+SITEMAP).encode()
            if u==SITEMAP:return ("<urlset xmlns='http://www.sitemaps.org/schemas/sitemap/0.9'><url><loc>"+target+"</loc></url></urlset>").encode()
            if u==target:
                if state["failure"]:raise state["failure"]
                return ("<title>Example Reader improves app revenue</title><main>Example Reader is a mobile app. The publisher implemented rewarded ads and improved ad revenue. "+("The Example Company publisher optimized eligible ad inventory. "*8)+"</main>").encode()
            raise RuntimeError("No other sitemap available")
        identity={"app":"Example Reader","publisher":"Example Company","store_id":"com.example.reader","source":"https://play.google.com/store/apps/details?id=com.example.reader","ads_disclosed":True}
        initial=GooglePublic(fetch,case_cache=cache).cases(identity)
        self.assertEqual(len(initial),1)
        self.assertTrue(cache)
        self.assertNotIn("_text",next(iter(cache.values()))[1][0])
        state["failure"]=TimeoutError("source timed out")
        retained=GooglePublic(fetch,case_cache=cache).cases(identity)
        self.assertTrue(retained[0]["cached_historical_case"])
        out=ranked_suggest(identity,retained)
        self.assertEqual(out["source"],target)
        self.assertIn("Previously read",out["decision"]["evidence_strength"])
        self.assertTrue(out["cached_historical_case"])
        self.assertIn("current source request failed",out["why"])
        state["failure"]=RuntimeError("Google public HTTP 429; no retry")
        self.assertEqual(GooglePublic(fetch,case_cache=cache).cases(identity),[])
        state["failure"]=TimeoutError("source timed out")
        other=dict(identity,store_id="com.example.other")
        self.assertEqual(GooglePublic(fetch,case_cache=cache).cases(other),[])
        next(iter(cache.values()))[1][0]["_read_monotonic"]-=4000
        self.assertEqual(GooglePublic(fetch,case_cache=cache).cases(identity),[])
