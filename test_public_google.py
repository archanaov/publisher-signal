import unittest,json
from public_google import GooglePublic,SITEMAP
from pitch import ranked_suggest
class PublicGoogleTests(unittest.TestCase):
    def test_exact_jsonld_and_robots(self):
        calls=[]
        obj={"@type":"SoftwareApplication","operatingSystem":"ANDROID","url":"https://play.google.com/store/apps/details?id=demo.reader","name":"Example Reader","author":{"name":"Example Company","url":"https://example.org"}}
        def fetch(u):
            calls.append(u)
            if u.endswith("robots.txt"):return b"User-agent: *\nAllow: /store/apps/details"
            return ("<script type='application/ld+json'>"+json.dumps(obj)+"</script><p>Contains ads</p><p>In-app purchases</p>").encode()
        g=GooglePublic(fetch);i=g.listing("demo.reader")
        self.assertEqual(i["publisher"],"Example Company");self.assertTrue(i["ads_disclosed"]);self.assertTrue(i["iap_disclosed"])
        self.assertEqual(len(calls),2)
        self.assertIsNone(g.listing("demo.other"))
    def test_disallowed_fails_closed(self):
        calls=[]
        def fetch(u):calls.append(u);return b"User-agent: *\nDisallow: /store/apps/details"
        self.assertIsNone(GooglePublic(fetch).listing("demo.reader"));self.assertEqual(len(calls),1)
    def test_case_from_sitemap_without_known_url(self):
        target="https://admob.google.com/home/resources/example-reader-native-ads/"
        def fetch(u):
            if u.endswith("robots.txt"):return ("User-agent: *\nAllow: /home\nSitemap: "+SITEMAP).encode()
            if u==SITEMAP:return ('<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>'+target+'</loc></url></urlset>').encode()
            if u==target:return ("<title>Example Reader improves native ads</title><main><p>Example Reader and Example Company used native ads in the Help Center and improved ad revenue. The publisher optimized the layout to prioritize user experience. </p>"+"<p>Detailed historical ad format and layout results for the app.</p>"*5+"</main>").encode()
            raise AssertionError(u)
        i={"app":"Example Reader","publisher":"Example Company","source":"https://play.google.com/store/apps/details?id=demo.reader","ads_disclosed":True}
        rows=GooglePublic(fetch).cases(i)
        self.assertEqual(len(rows),1)
        self.assertEqual(ranked_suggest(i,rows)["angle"],"Historical native placement strategy")

    def test_review_ad_words_not_listing_disclosure(self):
        obj={"@type":"SoftwareApplication","operatingSystem":"ANDROID","url":"https://play.google.com/store/apps/details?id=demo.reader","name":"Example Reader","author":{"name":"Example Company"}}
        def fetch(u):
            if u.endswith("robots.txt"):return b"User-agent: *\nAllow: /store/apps/details"
            return ("<script type='application/ld+json'>"+json.dumps(obj)+"</script><h2>About this app</h2><p>Ratings and reviews: contains ads and in-app purchases</p>").encode()
        identity=GooglePublic(fetch).listing("demo.reader")
        self.assertFalse(identity["ads_disclosed"]);self.assertFalse(identity["iap_disclosed"])
    def test_restricted_page_not_processed(self):
        obj={"@type":"SoftwareApplication","operatingSystem":"ANDROID","url":"https://play.google.com/store/apps/details?id=demo.reader","name":"Example Reader","author":{"name":"Example Company"}}
        def fetch(u):
            if u.endswith("robots.txt"):return b"User-agent: *\nAllow: /store/apps/details"
            return ("<meta name='robots' content='noai'><script type='application/ld+json'>"+json.dumps(obj)+"</script>").encode()
        g=GooglePublic(fetch)
        self.assertIsNone(g.listing("demo.reader"))
        self.assertIn("restricted",g.errors[0])

    def test_secondary_ad_manager_library_after_empty_primary(self):
        target="https://admanager.google.com/home/success-stories/example-reader-interstitial/"
        def fetch(u):
            if u.endswith("robots.txt"):
                return ("User-agent: *\nAllow: /home\nSitemap: "+u.replace("/robots.txt","/home/sitemap.xml")).encode()
            if u.endswith("sitemap.xml"):
                entry=("<url><loc>"+target+"</loc></url>") if "admanager" in u else ""
                return ('<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'+entry+'</urlset>').encode()
            if u=="https://admob.google.com/home/resources/":return b"<main>No matching cases</main>"
            if u==target:
                return ("<title>Example Reader interstitial experiment</title><main>Example Reader grew app revenue with interstitial ads. "+"It monitored usage and retention throughout the test. "*8+"</main>").encode()
            raise AssertionError(u)
        g=GooglePublic(fetch)
        rows=g.cases({"app":"Example Reader","publisher":"Example Company"})
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]["source"],target)
        self.assertEqual(rows[0]["kind"],"Historical Google Ad Manager publisher case")
        self.assertLessEqual(g.calls,10)

    def test_exact_listing_description_supplies_facts_without_search(self):
        from signal_engine import store_signals
        obj={"@type":"SoftwareApplication","operatingSystem":"ANDROID","url":"https://play.google.com/store/apps/details?id=demo.reader","name":"Example Reader","description":"Listen to audio drama episodes and chapters.","author":{"name":"Example Company","url":"https://example.org"}}
        def fetch(u):
            if u.endswith("robots.txt"):return b"User-agent: *\nAllow: /store/apps/details"
            return ("<script type='application/ld+json'>"+json.dumps(obj)+"</script><p>Contains ads</p>").encode()
        g=GooglePublic(fetch);g.feature_parser=store_signals;i=g.listing("demo.reader")
        self.assertTrue(i["product_features"]["episodic_audio"])
        self.assertEqual(ranked_suggest(i,[])["angle"],"Audio series: protect listening flow")

    def test_short_brand_verified_by_legal_name_in_body(self):
        from public_google import verify_case_identity
        i={"app":"Wave","publisher":"Example Financial Company"}
        self.assertTrue(verify_case_identity("wave","example financial company",["wave","example financial company"],"How Wave improves revenue","Example Financial Company operates the Wave finance app.",i))
        self.assertFalse(verify_case_identity("wave","example financial company",["wave","example financial company"],"How Wave improves revenue","Wave mobile app revenue.",i))
    def test_short_brand_only_slug_is_not_accepted(self):
        from public_google import verify_case_identity
        self.assertFalse(verify_case_identity("wave","example financial company",["wave"],"How Wave improves revenue","A wave of new app releases.",{}))
