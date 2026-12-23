import unittest
from pitch import ranked_suggest
from signal_engine import partner_queries,research_aliases,select_article_urls

class SpecificCases(unittest.TestCase):
    def setUp(self):
        self.identity={"app":"Example Utility: Free tools","publisher":"Example Studio Ltd.","source":"https://example.org/listing","ads_disclosed":True,"iap_disclosed":True,"ad_free_premium_source":"https://example.org/premium"}
        self.case={"scope":"Example Utility","exact_app":True,"monetization":True,"acquisition":False,"read_mode":"article extract","source":"https://admob.google.com/story","date":"2025-11-01"}
    def check(self,body,angle,contains):
        result=ranked_suggest(self.identity,[dict(self.case,_text=body)])
        self.assertEqual(result["angle"],angle)
        self.assertIn(contains,result["linkedin_opener"])
        self.assertIn("earlier",result["linkedin_opener"])
        self.assertEqual(result["source"],self.case["source"])
        self.assertIn("TapMind",result["opener"])
        return result
    def test_named_audience_network_addition(self):
        self.check("The team integrated Example Audience Network into its mediation and improved ad revenue.", "Historical mediation network diversification","diversifying demand partners")
    def test_operational_auction_efficiency(self):
        self.check("Example Utility previously used waterfall mediation. Bidding improved ad revenue while reducing time spent managing the setup.", "Historical operational auction efficiency","management effort")
    def test_sdk_latency(self):
        self.check("Example Utility's SDK upgrade reduced ad request latency and improved match rate, protecting app performance.", "Historical SDK latency strategy","latency")
    def test_interstitial_yield_from_actual_format_not_planned_rewards(self):
        r=self.check("Example Utility integrated an additional ad network and reported higher ad revenue. Interstitial eCPMs increased. The team plans to add rewarded video slots later.", "Historical interstitial yield","interstitial")
        self.assertIn("If interstitials are still active",r["linkedin_opener"])
        self.assertNotIn("rewarded",r["linkedin_opener"])
    def test_mediation_network_diversification_generic(self):
        self.check("Example Utility added several ad networks to its existing mediation and improved ad revenue.", "Historical mediation network diversification","diversifying demand partners")
    def test_planned_network_is_not_historical(self):
        r=ranked_suggest(self.identity,[dict(self.case,_text="Example Utility plans to add new ad networks to mediation to improve fill rate.")])
        self.assertNotEqual(r["angle"],"Historical mediation network diversification")
    def test_app_open_over_generic_premium(self):
        self.check("Example Utility increased app-open revenue through mediation waterfall optimization.",
                   "Historical app-open auction strategy","app-open")
    def test_rewarded_nonpayer_over_generic_premium(self):
        self.check("Example Utility used rewarded ads for non-payers. Ad ARPDAU increased.",
                   "Historical rewarded non-payer strategy","purchase conversion")
    def test_sdk_over_generic_premium(self):
        self.check("Example Utility wanted to reduce its SDK load. Unified auctions improved ad revenue.",
                   "Historical SDK efficiency strategy","SDK overhead")
    def test_native_over_generic_premium(self):
        self.check("Example Utility redesigned native ads in the Help Center and increased ad revenue.",
                   "Historical native placement strategy","Help Center")
    def test_native_demand_in_banner_placement(self):
        r=self.check("Example Utility introduced native demand into existing banner slots to increase auction competition. Ad revenue rose.",
                     "Historical native-in-banner auction strategy","banner placements")
        self.assertIn("still active",r["linkedin_opener"])
        self.assertIn("competition without adding ad slots",r["linkedin_opener"])
    def test_video_content_supported_by_preroll(self):
        self.check("Example Utility launched video content supported by pre-roll ad units, improving ad revenue while preserving user experience.",
                   "Historical content video monetization strategy","pre-roll")
    def test_planned_native_banner_not_claimed_as_past_action(self):
        r=ranked_suggest(self.identity,[dict(self.case,_text="Example Utility plans to introduce native demand into banner slots to improve auction competition.")])
        self.assertNotEqual(r["angle"],"Historical native-in-banner auction strategy")
    def test_distant_native_banner_not_joined(self):
        r=ranked_suggest(self.identity,[dict(self.case,_text="Example Utility introduced native demand. Later the team changed banner slots and improved auction competition.")])
        self.assertNotEqual(r["angle"],"Historical native-in-banner auction strategy")
    def test_header_bidding_migration(self):
        self.check("Example Utility migrated to Google Ad Manager and selected managed Prebid Server to reduce SDK maintenance. Ad revenue grew.",
                   "Historical managed header-bidding migration","header bidding")
    def test_preview_not_promoted(self):
        r=ranked_suggest(self.identity,[dict(self.case,_text="app-open revenue improved with mediation",read_mode="search preview",context_only=True)])
        self.assertNotIn("Historical",r["angle"])
    def test_unmatched_portfolio_game_not_attributed(self):
        r=ranked_suggest(self.identity,[dict(self.case,scope="Example Studio",exact_app=False,_text="rewarded ads for non-payers improved ad revenue")])
        self.assertNotEqual(r["angle"],"Historical rewarded non-payer strategy")
    def test_unrelated_distant_terms_not_joined(self):
        r=ranked_suggest(self.identity,[dict(self.case,_text="Example Utility had native ads and grew ad revenue. "+"Unrelated product specifications. "*30+"Help Center for another product.")])
        self.assertNotEqual(r["angle"],"Historical native placement strategy")
    def test_distant_help_center_not_claimed(self):
        r=ranked_suggest(self.identity,[dict(self.case,_text="Example Utility improved native ads and layout for higher ad revenue. "+"Unrelated product specifications. "*30+"Help Center for another product.")])
        self.assertEqual(r["angle"],"Historical native placement strategy")
        self.assertNotIn("Help Center",r["linkedin_opener"])
    def test_company_case_does_not_assign_app_placement(self):
        r=ranked_suggest(self.identity,[dict(self.case,scope="Example Studio",exact_app=False,_text="A different app redesigned native ads in the Help Center and increased ad revenue.")])
        self.assertNotEqual(r["angle"],"Historical native placement strategy")
    def test_query_aliases_generic(self):
        self.assertEqual(research_aliases("Example Utility - Calculator","Example Studio Ltd."),("Example Utility","Example Studio"))
        q=partner_queries("Example Utility - Calculator","Example Studio Ltd.")
        self.assertTrue(any('site:unity.com' in x for x in q))
        self.assertTrue(any('site:admob.google.com' in x for x in q))
        self.assertFalse(any('Calculator' in x for x in q))
    def test_read_priority(self):
        base={"exact_app":True,"title":"product","source":"https://company.org/product","product_doc":True}
        partner={"exact_app":False,"title":"case","source":"https://admob.google.com/story","monetization":True,"partner_case":True}
        self.assertEqual(select_article_urls([base,partner],[])[0],partner["source"])

class OwnershipExhibit(unittest.TestCase):
    def test_official_issuer_heading_and_exact_child(self):
        from publisher_context import ownership_candidate
        from datetime import date
        r={"url":"https://www.sec.gov/Archives/edgar/data/123/00012326000001/exhibit211-20251231.htm","date":None,"read_mode":"page text",
           "_text":"Exhibit 21.1\n\nEXAMPLE MEDIA HOLDINGS INC.\n\nSUBSIDIARIES\n\nOther Co Ltd\n\nExample Digital Media, LLC\n\nOther Inc."}
        match=ownership_candidate(r,"Example Digital Media, LLC",today=date(2026,12,22))
        self.assertTrue(match["verified"]);self.assertEqual(match["cik"],"123")
        self.assertEqual(match["name"],"EXAMPLE MEDIA HOLDINGS INC")
        self.assertIsNone(ownership_candidate(r,"Example Digital Media",today=date(2026,12,22)))
        self.assertIsNone(ownership_candidate(r,"Example Digital Media, LLC",today=date(2029,1,1)))


class DescriptorScope(unittest.TestCase):
    def test_short_brand_needs_app_cues(self):
        from signal_engine import case_matches_app_descriptor
        app="Example Connect: WiFi Hotspot Map"
        self.assertTrue(case_matches_app_descriptor(app,"Example Connect improves ad yield","Example Connect is an app that offers WiFi and finds a hotspot near you"))
        self.assertFalse(case_matches_app_descriptor(app," Example Connect improves ad yield","Example Connect released a finance app and grew ad revenue"))
        self.assertFalse(case_matches_app_descriptor(app,"Example Connect 2 improves ad yield","Example Connect is an app with WiFi hotspot map"))
        self.assertFalse(case_matches_app_descriptor("Example Connect: Game","Example Connect grows","Example Connect is a game app"))

class OwnershipLeadTests(unittest.TestCase):
    def test_incomplete_preview_can_be_read_but_not_used(self):
        from publisher_context import ownership_lead,ownership_candidate
        row={"url":"https://www.sec.gov/Archives/edgar/data/123/00012326000001/exhibit211.htm","title":"Exhibit 21.1 Subsidiaries","_text":"Example Digital Media, LLC", "read_mode":"search preview"}
        self.assertTrue(ownership_lead(row,"Example Digital Media, LLC"))
        self.assertIsNone(ownership_candidate(row,"Example Digital Media, LLC"))
        self.assertFalse(ownership_lead(row,"Unrelated Media, LLC"))
        self.assertFalse(ownership_lead(dict(row,url="https://example.org/exhibit211.htm"),"Example Digital Media, LLC"))

class CoBrandedScope(unittest.TestCase):
    def test_descriptive_by_publisher_requires_same_app_category(self):
        from signal_engine import co_branded_app_case
        identity={"app":"Fitness Tracker by ExampleBrand","publisher":"ExampleBrand","category":"FITNESS"}
        self.assertTrue(co_branded_app_case(identity,"ExampleBrand improved mobile ads","ExampleBrand is a fitness tracking app with advertising."))
        self.assertFalse(co_branded_app_case(identity,"ExampleBrand improved mobile ads","ExampleBrand is a finance app."))
        self.assertFalse(co_branded_app_case(identity,"OtherBrand improved mobile ads","ExampleBrand is a fitness tracking app."))
        self.assertFalse(co_branded_app_case(dict(identity,publisher="Different company"),"ExampleBrand improved mobile ads","ExampleBrand is a fitness tracking app."))

class HistoricalAdDesign(unittest.TestCase):
    def test_qualify_without_current_ad_disclosure(self):
        identity={"app":"Example Merge Game","publisher":"Example Studio","source":"https://apps.apple.com/example","ads_disclosed":False,"iap_disclosed":True}
        case={"source":"https://example.com/news/ad-design","historical_ad_design":"rewarded_opt_in","exact_app":True,"read_mode":"article extract"}
        result=ranked_suggest(identity,[case])
        self.assertEqual(result["angle"],"Historical opt-in rewarded ad design")
        self.assertIn("If that format is still",result["linkedin_opener"])
        self.assertEqual(result["level"],"qualification")
        case["read_mode"]="search preview";case["context_only"]=True
        self.assertNotEqual(ranked_suggest(identity,[case])["angle"],"Historical opt-in rewarded ad design")

class RewardedContentUnlock(unittest.TestCase):
    def test_verified_rewarded_video_unlock(self):
        identity={"app":"Sample Drama","source":"https://example.org/store","ads_disclosed":True,"iap_disclosed":True}
        case={"scope":"Sample Drama","source":"https://example.org/case","date":"2026-10-01","exact_app":True,"monetization":True,"acquisition":False,"read_mode":"page text","_text":"Sample Drama integrated rewarded ads and full screen native ads. Rewarded Ads allowed\n viewers to unlock more episodes. Ad revenue and match rates grew."}
        r=ranked_suggest(identity,[case])
        self.assertEqual(r["angle"],"Historical rewarded content unlock strategy")
        self.assertIn("unlock",r["linkedin_opener"])
        self.assertIn("still active",r["linkedin_opener"])

class ExecutedFormatCases(unittest.TestCase):
    def setUp(self):
        self.identity={"app":"Sample Audio: Stories and Radio","publisher":"Sample Audio Ltd.","source":"https://example.org/store","ads_disclosed":True,"iap_disclosed":True}
        self.base={"scope":"Sample Audio","source":"https://example.org/case","date":"2026-03-18","exact_app":False,"monetization":True,"acquisition":False,"read_mode":"article extract"}
    def test_executed_portfolio_fullscreen_scope(self):
        from signal_engine import verified_format_case_scope
        body="Sample Audio sought to scale monetization across its app portfolio while preserving the listening experience. By activating banner, interstitial, and rewarded video formats, Sample Audio grew ad revenue while supporting engagement."
        scoped=verified_format_case_scope("Sample Audio","Sample Audio Ltd.","Sample Audio and Partner grow ad revenue",body)
        self.assertTrue(scoped)
        r=ranked_suggest(self.identity,[dict(self.base,_text=body,verified_format_scope=scoped)])
        self.assertEqual(r["angle"],"Historical fullscreen and rewarded strategy")
        self.assertIn("earlier",r["linkedin_opener"])
        self.assertIn("If those formats still run",r["linkedin_opener"])
        self.assertIn("publisher or portfolio",r["why"])
        self.assertNotIn("Sample Audio: Stories and Radio",r["linkedin_opener"])
    def test_named_native_reel_case_without_quantified_result(self):
        from signal_engine import verified_format_case_scope
        identity=dict(self.identity,app="Sample News: Local Stories",publisher="Sample Media Ltd.")
        body="Sample News integrated the partner SDK with native reel-style ads developed for Sample News’s format. The ads blended into the content flow. Revenue uplift was meaningful. The partner suggested investigating app-open placements in the future."
        self.assertTrue(verified_format_case_scope("Sample News","Sample Media Ltd.","Sample News unlocks incremental revenue",body))
        r=ranked_suggest(identity,[dict(self.base,scope="Sample News",_text=body,verified_format_scope=True)])
        self.assertEqual(r["angle"],"Historical native reel/video strategy")
        self.assertIn("reel-style",r["linkedin_opener"])
        self.assertIn("without interrupting the feed",r["linkedin_opener"])
        self.assertNotIn("app-open",r["linkedin_opener"])
    def test_planned_or_other_app_not_promoted(self):
        from signal_engine import verified_format_case_scope
        for body in ["Sample News plans to integrate native reel-style ads to boost revenue.","Sample News plans to introduce ads. Unrelated App integrated an SDK with native reel-style ads to grow revenue.","Sample News could have integrated the SDK with native reel-style ads to grow revenue."]:
            self.assertFalse(verified_format_case_scope("Sample News","Sample Media Ltd.","Sample News unlocks revenue",body))
    def test_preview_or_foreign_portfolio_not_promoted(self):
        body="Sample Audio integrated interstitial and rewarded video ads for higher revenue across its app portfolio."
        for flags in ({"verified_format_scope":False},{"verified_format_scope":True,"read_mode":"search preview"},{"verified_format_scope":True,"context_only":True}):
            r=ranked_suggest(self.identity,[dict(self.base,_text=body,**flags)])
            self.assertNotEqual(r["angle"],"Historical fullscreen and rewarded strategy")
    def test_exact_outstream_case(self):
        body="Sample Audio incorporated outstream video advertising into its app, improving ad revenue while preserving engagement."
        r=ranked_suggest(self.identity,[dict(self.base,_text=body,exact_app=True)])
        self.assertEqual(r["angle"],"Historical outstream video strategy")
        self.assertIn("outstream",r["linkedin_opener"])

class ProductAndTrendFallback(unittest.TestCase):
    def setUp(self):
        from signal_engine import store_signals
        self.scanner=store_signals
    def check(self,body,feature,angle,phrase):
        identity={"app":"Example app","publisher":"Example Publisher","source":"https://example.org/store","ads_disclosed":True,**self.scanner(body)}
        self.assertTrue(identity["product_features"][feature])
        r=ranked_suggest(identity,[])
        self.assertEqual(r["angle"],angle)
        self.assertIn(phrase,r["linkedin_opener"])
        self.assertNotIn("currently using AdMob",r["linkedin_opener"])
    def test_weather_product(self):
        self.check("Weather forecast and local severe weather alerts.","weather_alerts","Weather utility: protect time-sensitive information","alerts")
    def test_audio_product(self):
        self.check("Listen to serialized audio drama episodes and new chapters.","episodic_audio","Audio series: protect listening flow","playback")
    def test_sports_update(self):
        self.check("Live scores and football match updates.","live_scores","Sports updates: protect live-score experience","live scores")
    def test_vpn_product(self):
        self.check("VPN with secure connection and private proxy.","vpn_connection","Connectivity utility: preserve connection flow","connection")
    def test_health_product_context(self):
        self.check("Daily nutrition and health tracking with a food log.","health_tracking","Health utility: contextual ad yield","sensitive health data")
    def test_photo_product(self):
        self.check("Photo gallery with editing and recover deleted photos.","photo_tools","Photo tools: preserve editing and browsing flow","editing")
    def test_caller_id_product(self):
        self.check("Caller ID, call blocking, spam calls and phone dialer.","call_identity","Caller ID: preserve call experience","interrupting calls")
    def test_no_ads_does_not_create_product_pitch(self):
        identity={"app":"Sample Audio","source":"https://example.org/store","ads_disclosed":False,**self.scanner("Audio drama episodes and listening")}
        self.assertEqual(ranked_suggest(identity,[])["level"],"qualification")
    def test_modeled_percentages_in_openers(self):
        from test_pitch_selection import trend
        r=ranked_suggest({"app":"Sample App","source":"https://example.net/store","ads_disclosed":True},[],{"source":"https://appgoblin.info/apps/demo.app","summaries":{"weekly_global_estimates":{"weeks":trend()}}})
        self.assertIn("40%",r["why"])
        self.assertIn("-10%",r["why"])
        self.assertNotIn("40%",r["linkedin_opener"])
        self.assertNotIn("AppGoblin",r["opener"])
        self.assertNotIn("AppGoblin",r["linkedin_opener"])
        self.assertIn("ad revenue per active user",r["linkedin_opener"])
    def test_ai_makeover_uses_non_face_targeting(self):
        self.check("AI makeover and virtual makeup for photos with a face editor.","image_makeover","AI image tools: protect creation flow","face data")
    def test_cooking_games_protect_core_actions(self):
        self.check("Cooking game: serve customers before orders expire.","timed_cooking_game","Cooking games: protect timed gameplay","gameplay")
    def test_daily_game_fallback_no_membership_claim(self):
        self.check("Enjoy fresh daily puzzles and word games.","daily_games","Daily puzzles: protect repeat play","completed puzzles")
