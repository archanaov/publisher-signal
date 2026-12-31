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
