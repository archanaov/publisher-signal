import unittest
from pitch import ranked_suggest,implemented_format_evidence
from signal_engine import corroborated_short_app_case

class NewGenericCasePrecision(unittest.TestCase):
    def setUp(self):
        self.i={"app":"Example App","publisher":"Example Company","source":"https://example.org/store","ads_disclosed":True,"iap_disclosed":True}
        self.case={"scope":"Example App","source":"https://example.org/case","exact_app":True,"date":"2026-08-01","monetization":True,"acquisition":False,"read_mode":"article extract"}
    def run_case(self,body,angle,phrase,identity=None):
        i=identity or self.i
        out=ranked_suggest(i,[dict(self.case,_text=body)])
        self.assertEqual(out["angle"],angle)
        self.assertIn(phrase,out["linkedin_opener"])
        self.assertIn("TapMind",out["linkedin_opener"])
        return out
    def test_distinctive_store_domain_corrobates_punctuated_short_brand(self):
        i={"app":"Puzz'link - Daily Rewards & Events","publisher":"Studio XYZ","website_links":[{"role":"website","url":"https://puzz-link.app/"}]}
        title="Puzz'link boosts ad revenue by adding networks"
        body="Puzz'link, a popular companion mobile app, added three new ad networks to mediation and increased eCPM."
        self.assertTrue(corroborated_short_app_case(i,title,body))
        self.assertFalse(corroborated_short_app_case(dict(i,website_links=[{"role":"privacy","url":"https://puzz-link.app/privacy"}]),title,body))
        self.assertFalse(corroborated_short_app_case(i,"Puzz'link 2 boosts ad revenue",body))
    def test_native_mrec(self):
        self.run_case("Example App integrated the SDK using the medium rectangle (MREC) native format. This supported user experience and ad revenue.", "Historical native MREC strategy","MREC")
    def test_native_mrec_conditional(self):
        for body in ["Example App plans to integrate native MREC ads to improve ad revenue.","Example App never used native MREC ads to boost revenue."]:
            self.assertIsNone(implemented_format_evidence(body))
    def test_banner_floor(self):
        self.run_case("The app tested floor prices for existing banners to improve eCPM without adding new ads.","Historical banner floor testing","floor prices on banner ads")
    def test_bidding_waterfall(self):
        self.run_case("Example App implemented real-time bidding alongside waterfall demand. It measured ad revenue and retention.","Historical bidding and waterfall strategy","bidding and waterfall")
    def test_bidding_not_waterfall(self):
        out=ranked_suggest(self.i,[dict(self.case,_text="Example App implemented real-time bidding. Ad revenue grew.")])
        self.assertNotEqual(out["angle"],"Historical bidding and waterfall strategy")
    def test_bidder_diversification(self):
        self.run_case("Example App adopted Prebid-based header bidding to expand the bidder pool and diversify demand sources. Ad revenue grew.","Historical bidder diversification","header bidding")
    def test_short_brand_corroborated(self):
        i={"app":"A1go","publisher":"A1go","source":"https://example.org/store"}
        self.assertTrue(corroborated_short_app_case(i,"How A1go expands monetization","A1go app uses header bidding to increase demand."))
        self.assertFalse(corroborated_short_app_case(i,"How A1go expands monetization","Another app uses bidding, A1go is a designer."))
    def test_short_name_legal_corroborated(self):
        i={"app":"Wave","publisher":"Example Financial Company"}
        self.assertTrue(corroborated_short_app_case(i,"Wave boosts ad yield","Example Financial Company and the Wave finance app use bidding."))
        self.assertFalse(corroborated_short_app_case(i,"Wave boosts ad yield","Wave mobile app uses bidding."))
    def test_short_brand_sequel(self):
        self.assertFalse(corroborated_short_app_case({"app":"A1go","publisher":"A1go"},"A1go 2 ad revenue","The A1go app uses bidding."))
    def test_specific_format_beats_broad_bidding(self):
        self.run_case("Example App implemented bidding alongside waterfall demand to increase app-open ad revenue.","Historical app-open auction strategy","app-open")

    def test_descriptive_developer_alias(self):
        from signal_engine import research_aliases
        self.assertEqual(research_aliases("Sample - Alarm Clock","Sleep Tracker & Alarm Clock by ExampleStudio"),("Sample","ExampleStudio"))

    def test_exact_case_and_appgoblin_trend_fuse(self):
        from datetime import date,timedelta
        from signal_engine import store_signals
        i=dict(self.i,app="Sample Alarm",**store_signals("Alarm clock and wake-up alarm with challenges."))
        start=date.today()-timedelta(days=date.today().weekday()+7)
        weeks=[]
        for j in range(8):
            weeks.append({"Week beginning":(start-timedelta(days=j*7)).isoformat(),"Weekly Active Users":103 if j<4 else 100,"Weekly Ad Revenue":64 if j<4 else 100})
        ag={"source":"https://appgoblin.info/apps/sample.app","summaries":{"weekly_global_estimates":{"weeks":weeks},"summary":{"metrics":{"Estimated monthly active users":100000,"Estimated monthly ad revenue (USD)":6000}}}}
        r=ranked_suggest(i,[dict(self.case,_text="Sample Alarm tested floor prices of banner ads, improving yield and preserving alarm dismissal.")],ag)
        self.assertEqual(r["angle"],"Historical banner floor testing")
        self.assertIn("floor prices",r["linkedin_opener"])
        self.assertNotIn("AppGoblin",r["linkedin_opener"])
        self.assertIn("38%",r["why"])
        self.assertNotIn("40%",r["linkedin_opener"])
        self.assertIn("wake-up tasks",r["linkedin_opener"])
        self.assertIn(ag["source"],r["sources"])
        self.assertNotIn("ARPDAU",r["linkedin_opener"])

    def test_read_case_for_descriptive_store_publisher(self):
        from unittest.mock import patch
        from signal_engine import Desk
        url="https://verve.com/case-studies/example-utility/"
        store="https://play.google.com/store/apps/details?id=demo.alarm"
        title="ExampleStudio's Sample alarm clocks record ad revenue growth"
        body="ExampleStudio's Sample app primarily used banner ads. The publisher tested different floor prices on existing banners, adjusted them, and improved advertising yield and eCPM. The app supports alarm dismissal and wake-up tasks. Ad revenue increased after the tests."
        def row(u,t,b):return {"url":u,"title":t,"excerpts":[b]}
        class Client:
            def search(self,objective,queries):
                if "exact official Google Play" in objective:
                    return {"results":[row(store,"Sample - Alarm Clock - Apps on Google Play","[Sleep Tracker & Alarm Clock by ExampleStudio](https://play.google.com/store/apps/dev?id=22)\nContains ads\nIn-app purchases. Alarm clock and wake-up tasks.")]}
                return {"results":[row(url,title,body)]}
            def fetch_articles(self,urls,objective):
                return {"results":[row(url,title,body)] if url in urls else []}
        with patch("signal_engine.signals",return_value=None):
            out=Desk(lambda:Client()).research("demo.alarm",deep=True)
        self.assertEqual(out["recommendation"]["source"],url)
        self.assertEqual(out["recommendation"]["angle"],"Historical banner floor testing")
        self.assertIn("floor prices",out["recommendation"]["linkedin_opener"])
        self.assertNotIn("AppGoblin",out["recommendation"]["linkedin_opener"])

    def test_dated_ad_removal_benefit(self):
        from datetime import date
        from publisher_context import news_row
        row={"url":"https://example.org/news/v5","title":"Sample Game update","_text":"Sample Game upgraded the ad-removal pass with new benefits and a permanent ad skip. Players can choose whether to keep watching videos for rewards.","date":date.today().isoformat(),"read_mode":"article extract"}
        matched=news_row(row,"Example Studio","Sample Game",("example.org",),verified=True)
        self.assertEqual(matched["news_signal"],"ad_free_benefit_update")
        out=ranked_suggest(dict(self.i,app="Sample Game"),[matched])
        self.assertEqual(out["angle"],"Recent ad-free benefit update")
        self.assertIn("paid ad skips",out["linkedin_opener"])
        self.assertNotIn("AppGoblin",out["linkedin_opener"])
        self.assertIsNone(news_row(dict(row,url="https://unrelated.example.net/news/v5"),"Example Studio","Sample Game",("example.org",),verified=True))

    def test_verified_short_distinctive_social_brand(self):
        from signal_engine import corroborated_short_app_case
        i={"app":"A1go","publisher":"A1go"}
        self.assertTrue(corroborated_short_app_case(i,"How A1go grew ad revenue","A1go is a London based social media platform and works with an ad partner."))
        self.assertFalse(corroborated_short_app_case({"app":"Wave","publisher":"Other Company"},"How Wave improved ad revenue","Wave is a London based social media platform."))
    def test_prebid_expanded_partner_selection(self):
        r=self.run_case("Example App was limited to a small bidder pool. It explored Prebid-based header bidding. After integrating the new solutions, the SDK expanded the selection of in-app bidding partners. Revenue grew.","Historical bidder diversification","header bidding")
        self.assertIn("eligible existing auction routes",r["linkedin_opener"])
    def test_ab_test_switch_from_waterfall(self):
        self.run_case("Example App had a waterfall SDK and wanted to evaluate in-app bidding. The team conducted a two-week A/B test and reported ad revenue growth.","Historical bidding and waterfall strategy","bidding and waterfall")

    def test_no_provider_names_in_all_generated_drafts(self):
        from test_pitch_selection import trend
        ag={"source":"https://appgoblin.info/apps/example.app","summaries":{
          "summary":{"metrics":{"Estimated monthly active users":22000,"Estimated weekly installs":800,"Estimated monthly installs":3200,"Estimated monthly ad revenue (USD)":400,"Estimated monthly IAP revenue (USD)":100}},
          "weekly_global_estimates":{"weeks":trend()},"sdk_scan":{"detections":{"Mediation":["admob.com"]}}}}
        scenarios=[
          (dict(self.i),[],ag),
          (dict(self.i,ads_disclosed=False),[],ag),
          (dict(self.i,app="Investment Tracker"),[],ag),
          (dict(self.i),[dict(self.case,_text="Example App tested floor prices on banner ads and improved ad revenue.")],ag),
          (dict(self.i),[],{"source":ag["source"],"summaries":{"charts":{"markets":{"India":4}}}}),
          (dict(self.i),[],{"source":ag["source"],"summaries":{"country_history":{"status":"estimated","top_country":"IN","estimated_installs":1200,"comparable_countries":5,"share_of_comparable_tracked_country_installs_pct":55}}}),
        ]
        for ident,cases,report in scenarios:
            r=ranked_suggest(ident,cases,report)
            for key in ("opener","linkedin_opener"):
                self.assertNotRegex(r[key].lower(),r"appgoblin|sensortower|sensor tower|appmagic|modeled.*\\d+%")

    def test_planned_ad_skip_announcement_is_not_completed(self):
        from datetime import date
        from publisher_context import news_row
        row={"url":"https://support.example.net/portals/1234/customer-news/9","title":"Sample Game Remove Ads Pass product notice","_text":"The Sample Game team announces an upcoming update. A new benefit will be introduced to the Remove Ads 30-Day Pass. The actual release time may vary. Paid players retain their pass benefits.","date":date.today().isoformat(),"read_mode":"article extract"}
        link={"url":"https://support.example.net/portals/1234","role":"support"}
        self.assertIsNone(news_row(row,"Example Studio","Sample Game",(),verified=True,support_links=[dict(link,url="https://support.example.net/portals/4321")]))
        n=news_row(row,"Example Studio","Sample Game",(),verified=True,support_links=[link])
        self.assertEqual(n["news_signal"],"ad_free_benefit_announcement")
        out=ranked_suggest(dict(self.i,app="Sample Game"),[n])
        self.assertIn("announced changes",out["linkedin_opener"])
        self.assertNotIn("recently updated",out["linkedin_opener"])

    def test_small_groups_brand_trust(self):
        self.run_case("Example App used A/B testing with small user groups and carefully checked retention and brand integrity before expanding ad placements.","Historical controlled ad rollout","controlled groups",dict(self.i,category="FINANCE"))
    def test_banner_placement_optimization(self):
        self.run_case("Example App adjusted the banner ad location and increased revenue while maintaining the user experience.","Historical banner placement optimization","banner ad placements")
