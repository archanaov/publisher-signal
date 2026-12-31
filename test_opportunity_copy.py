"""Replays of independently read primary cases, paraphrased; no live provider calls."""
import unittest
from pitch import ranked_suggest, concrete_reward_value

class EvidenceSpecificCopy(unittest.TestCase):
    case={"scope":"Example","source":"https://admob.google.com/story","monetization":True,"exact_app":True,"date":"","read_mode":"article extract","acquisition":False,"result_year":2025}
    def rank(self,app,body,features=None,paid=False,case=None):
        identity={"app":app,"publisher":"Example Publisher","source":"https://example.org/store","ads_disclosed":True,"iap_disclosed":paid,"product_features":features or {}}
        return ranked_suggest(identity,[dict(case or self.case,_text=body)])
    def test_actual_opt_in_car_reward_over_generic_break(self):
        # Google AdMob /resources/deguci-games-boosts-arpdau-by-10-percentage-with-rewarded-video/
        body="The publisher filled natural pauses with rewarded video ad units. These rewarded ads offered players the option to watch an ad in exchange for rewards, including the ability to try new cars. Rewarded ad revenue and retention increased."
        r=self.rank("Car Parking Traffic Simulator",body,{"driving_missions":True},True)
        self.assertEqual(r["angle"],"Historical reward value exchange")
        self.assertIn("try new cars",r["linkedin_opener"])
        self.assertIn("If still active",r["linkedin_opener"])
        self.assertIn("without changing rewards",r["linkedin_opener"])
        self.assertIn("purchase conversion",r["decision"]["validation"])
        self.assertLess(len(r["linkedin_opener"]),300)
        self.assertEqual(r["opener"],r["linkedin_opener"])
    def test_reward_not_planned_or_from_another_app(self):
        for body in ["The publisher introduced rewarded ads at natural pauses. The team plans to let players try new cars in exchange for watching an ad.",
            "Another app implemented rewarded ads and offered free coins in exchange for watching.",
            "The publisher might consider rewarded ads offering free lives in exchange for watching.",
            "The publisher introduced rewarded ads, but players could try new cars in a separate app."]:
            self.assertIsNone(concrete_reward_value(body),body)
            self.assertNotEqual(self.rank("Example",body)["angle"],"Historical reward value exchange",body)
    def test_auction_without_more_ads_is_measurable(self):
        # Google AdMob /resources/go-rewards-achieves-fourteen-percent-revenue-growth-by-adding-new-ad-networks-to-mediation/
        body="The team wanted more from existing ad inventory without adding more ads. They integrated three new ad networks in mediation and competition for the same ad space increased. Ad revenue and eCPM improved."
        r=self.rank("Go'Rewards",body)
        self.assertEqual(r["angle"],"Historical mediation network diversification")
        self.assertIn("rather than add more ads",r["linkedin_opener"])
        self.assertIn("net revenue per request",r["linkedin_opener"])
        self.assertIn("without increasing ad frequency",r["decision"]["validation"])
        self.assertLess(len(r["linkedin_opener"]),300)
        self.assertNotIn("AdMob",r["opener"])
    def test_latency_document_editor_not_generic_tech(self):
        # Google AdMob /resources/metamobile-unlocks-91-point-5-percentage-arpdau-uplift-through-early-adoption-of-the-gma-next-gen-sdk/
        body="The publisher adopted an SDK with reduced device footprint and improved ad request latency. The app saw higher ARPDAU and match rates."
        r=self.rank("Edit Word",body,{"document_editing":True},True)
        self.assertEqual(r["angle"],"Historical SDK latency strategy")
        self.assertIn("editing or saving",r["linkedin_opener"])
        self.assertIn("load time",r["linkedin_opener"])
    def test_latency_show_rate_not_assumed_current(self):
        # Google AdMob /resources/airfind-achieves-50-percent-arpu-lift-with-gma-next-gen-sdk-adoption/
        body="The publisher implemented an SDK for faster ad loading. Ad request latency fell, show rate increased and revenue per user rose."
        r=self.rank("S'more",body)
        self.assertEqual(r["angle"],"Historical SDK latency strategy")
        self.assertIn("show rate",r["linkedin_opener"])
        self.assertIn("monitoring",r["linkedin_opener"])
        self.assertNotIn("guaranteed",r["linkedin_opener"].lower())
    def test_scope_protects_exact_reward(self):
        body="The publisher introduced rewarded video ads offering the option to watch in exchange for free coins."
        r=self.rank("Example",body,case=dict(self.case,exact_app=False))
        self.assertNotEqual(r["angle"],"Historical reward value exchange")
if __name__=="__main__": unittest.main()
