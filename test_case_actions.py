import unittest
from pitch import ranked_suggest
from case_actions import action_candidates
from datetime import date

FIXTURES=(
("Radio FM","https://admob.google.com/home/resources/radiofm-achieves-20-increase-arpdau-app-open-ads/","In 2019 RadioFM integrated app open ads into its Android app to grow revenue while protecting listeners. The team capped ad display to twice a day per user and monitored retention and negative reviews in a two-week A/B test. App open ads increased eCPM by 13% and ARPDAU by 20%, without cannibalizing revenue from other existing ad formats. Retention was steady.","Historical app-open frequency cap","two-per-day","retention"),
("Voice Changer","https://admob.google.com/home/resources/baviux-sees-twenty-five-percent-boost-total-revenue-admob-rewarded-ads/","Baviux implemented rewarded ads in Voice Changer to give users content for free without interrupting the user journey. It A/B tested one rewarded ad for each voice effect against paying to unlock all five voice effects. The app achieved 25% increase in total revenue and better reviews. Baviux integrated rewarded ads alongside IAP.","Historical optional feature unlock","voice effect","purchase conversion"),
("Ludo King","https://admob.google.com/home/resources/gametion-tech-boosts-ludo-kings-revenue-15-percent-with-admob-bidding/","Gametion previously managed Ludo King monetization via third-party mediation, causing manual CPM optimization, delayed CPM reporting, crashes and instability. The team tried real-time bidding with AdMob, avoiding multiple SDKs. Three-month test grew overall revenue 15% and ARPDAU 30%, CPM 35%. Gametion saw 99.94% stability with bidding.","Historical auction yield with stability protection","bidding","crash rate"),
("Merge Mansion","https://unity.com/resources/metacore","Merge Mansion shifted from IAP-only to hybrid ads and IAP with Unity LevelPlay. Metacore tested six recommended rewarded ad placements in two countries among D30+ non-payers. The team established segmentation, cooldown and capping, and monitored network results and latency. After refinement, the six tested rewarded placements rolled out worldwide to non-payers. IAP and ARPDAU boosted 5x among non-payers.","Historical segmented rewarded rollout","non-paying","cooldown"),
)
def case(row):
    return {"scope":row[0],"source":row[1],"_text":row[2],"exact_app":True,"monetization":True,"acquisition":False,"read_mode":"article extract","date":"2025-03-18" if row[0]=="Merge Mansion" else ""}
class CaseActions(unittest.TestCase):
    def test_documented_actions(self):
        for row in FIXTURES:
            with self.subTest(app=row[0]):
                i={"app":row[0],"publisher":"Example","ads_disclosed":True,"iap_disclosed":True,"source":"https://example.org/app"}
                out=ranked_suggest(i,[case(row)])
                self.assertEqual(out["angle"],row[3])
                self.assertIn(row[4],out["linkedin_opener"])
                self.assertIn(row[5],out["decision"]["validation"])
                self.assertIn("earlier",out["linkedin_opener"])
                self.assertNotIn("AppGoblin",out["linkedin_opener"])
                self.assertEqual(out["linkedin_opener"].count("Open to a"),1)
    def test_scope_and_read_guards(self):
        for flags in ({"context_only":True},{"exact_app":False},{"read_mode":"search preview"},{"monetization":False}):
            self.assertFalse(action_candidates(dict(case(FIXTURES[0]),**flags),"Example"))
    def test_hypothetical_and_unrelated(self):
        for text in ("We plan to introduce app open ads and frequency capping. Retention improved and ad revenue grew in another app.","We could introduce app open ads. Retention improved and ad revenue grew with a separate app.","The app will implement rewarded ads to unlock voice effects. Total revenue improved."):
            self.assertFalse(action_candidates(dict(case(FIXTURES[0]),_text=text),"Example"))
if __name__=="__main__":unittest.main()

class LiveSourceRegression(unittest.TestCase):
    def test_compact_app_brand_with_exact_link(self):
        from signal_engine import exact_store_brand_case
        i={"app":"Radio FM","publisher":"RadioFM"}
        title="RadioFM achieves increased ARPDAU with app open ads"
        body="RadioFM is a radio app, [RadioFM](https://play.google.com/store/apps/details?id=com.radio.fmradio)."
        self.assertTrue(exact_store_brand_case(i,title,body,"com.radio.fmradio"))
        self.assertTrue(exact_store_brand_case(i,title,"RadioFM is a popular radio app."))
        self.assertFalse(exact_store_brand_case(i,"RadioFM 2 boosts ad revenue",body,"com.radio.fmradio"))
        self.assertFalse(exact_store_brand_case(dict(i,publisher="Unrelated Studio"),title,"RadioFM is a popular radio app."))
        self.assertFalse(exact_store_brand_case(dict(i,publisher="Unrelated Studio"),title,"RadioFM is a popular radio app. com.radio.fmradio.other","com.radio.fmradio"))
    def test_audio_not_news(self):
        from signal_engine import store_signals
        from pitch import product_ad_guard
        i={"app":"Sample Radio","publisher":"Example","source":"https://example.org/store","ads_disclosed":True}
        i.update(store_signals("Listen to internet radio stations, view news headlines and stories, stream entertainment channels."))
        self.assertTrue(i["product_features"]["live_audio"])
        self.assertIn("station playback",product_ad_guard(i))
        out=ranked_suggest(i,[])
        self.assertNotEqual(out["angle"],"News feed: protect readership")
    def test_live_case_collector_replay(self):
        from unittest.mock import patch
        from signal_engine import Desk
        source=FIXTURES[0][1]
        listing="https://play.google.com/store/apps/details?id=com.radio.fmradio"
        title="RadioFM achieves 20% increase in ARPDAU with app open ads"
        # Primary public source facts, compact brand spelling and heading-like
        # text reproduced as a short independent fact summary, not full article.
        body=("RadioFM integrated app open ads into the Android app. Limited ad display to two opens per day per user. "
              "The results included eCPM increase and ARPDAU increase with steady retention. "
              "RadioFM is a popular radio app with stations from around the world. "
              "[RadioFM](https://play.google.com/store/apps/details?id=com.radio.fmradio). "
              "A two-week test tracked retention and negative reviews; the app increased ad revenue.")
        def row(u,t,b):return {"url":u,"title":t,"excerpts":[b]}
        class Client:
            def search(self,objective,queries):
                if "exact official Google Play" in objective:
                    return {"results":[row(listing,"Radio FM - Apps on Google Play","[RadioFM](https://play.google.com/store/apps/developer?id=RadioFM)\nContains ads\nIn-app purchases. Listen to radio stations. [Website](https://appradiofm.com/)")]}
                return {"results":[row(source,title,body)]}
            def fetch_articles(self,urls,objective):
                return {"results":[row(source,title,body)] if source in urls else []}
        with patch("signal_engine.signals",return_value=None):
            result=Desk(lambda:Client()).research("com.radio.fmradio",deep=True)
        self.assertEqual(result["recommendation"]["angle"],"Historical app-open frequency cap")
        self.assertIn("two-per-day",result["recommendation"]["linkedin_opener"])

    def test_owner_titled_hybrid_case_collector(self):
        from signal_engine import Desk,partner_named_app_case,hybrid_ad_revenue_outcome
        from unittest.mock import patch
        source=FIXTURES[1][1]
        listing="https://play.google.com/store/apps/details?id=com.baviux.voicechanger"
        title="Baviux sees total revenue boost with rewarded ads"
        body=("Baviux integrated rewarded ads alongside IAP. The team A/B tested rewarded ads "
              "against purchases to unlock voice effects in Voice Changer app. Users could either buy "
              "the bundle or view a rewarded ad for each effect. Rewarded ads grew total revenue by "
              "25% alongside IAP. The team tracked user experience and earnings during the test.")
        i={"app":"Voice changer with effects","publisher":"Baviux"}
        self.assertTrue(partner_named_app_case(i,title,body,"com.baviux.voicechanger"))
        self.assertTrue(hybrid_ad_revenue_outcome(body))
        self.assertFalse(partner_named_app_case(dict(i,publisher="Unrelated Studio"),title,body))
        self.assertFalse(partner_named_app_case(dict(i,app="Voice changer with effects Pro"),title,body))
        self.assertFalse(partner_named_app_case(i,title,"Baviux tested a camera app and showed effects."))
        self.assertFalse(hybrid_ad_revenue_outcome("We plan to launch rewarded ads; total revenue may grow. In-app purchases remain."))
        def row(u,t,b):return {"url":u,"title":t,"excerpts":[b]}
        class Client:
            def search(self,objective,queries):
                if "exact official Google Play" in objective:
                    return {"results":[row(listing,"Voice changer with effects - Apps on Google Play","[Baviux](https://play.google.com/store/apps/developer?id=Baviux)\nContains ads\nIn-app purchases. Voice effects. [Website](https://baviux.com/)")]}
                return {"results":[row(source,title,body)]}
            def fetch_articles(self,urls,objective):
                return {"results":[row(source,title,body)] if source in urls else []}
        with patch("signal_engine.signals",return_value=None):
            result=Desk(lambda:Client()).research("com.baviux.voicechanger",deep=True)
        self.assertEqual(result["recommendation"]["angle"],"Historical optional feature unlock",str((result.get("identity"),result.get("evidence"),result.get("article_checks"))))
        self.assertIn("voice effect",result["recommendation"]["linkedin_opener"])

    def test_auction_result_with_vendor_verb(self):
        row=FIXTURES[2]
        body=("Ludo King had low revenue and its prior mediation had crashes. The team decided to try "
              "out bidding from AdMob. Its overall revenue grew by 15%, ARPDAU by 30%, and CPM "
              "by 35%. The company saw 99.94% stability with bidding and integrated fewer SDKs.")
        i={"app":row[0],"publisher":"Example","ads_disclosed":True,"iap_disclosed":True,"source":"https://example.org/app"}
        result=ranked_suggest(i,[dict(case(row),_text=body)])
        self.assertEqual(result["angle"],"Historical auction yield with stability protection")
        self.assertIn("crash rate",result["decision"]["validation"])
