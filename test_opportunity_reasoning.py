import unittest
from datetime import date,timedelta
from pitch import ranked_suggest
from opportunity_reasoning import current_objectives

class CurrentObjectives(unittest.TestCase):
    def setUp(self):
        self.identity={"app":"Example Reader","publisher":"Example Co","ads_disclosed":True,"iap_disclosed":True,"source":"https://example.com/store","website_links":[{"role":"website","url":"https://example.com/"}]}
        self.case={"scope":"Example Reader","exact_app":True,"partner_case":False,"first_party":True,"source":"https://example.com/news","monetization":True,"acquisition":False,
           "date":date.today().isoformat(),"read_mode":"page text"}
    def rank(self,body,**kwargs):
        return ranked_suggest(self.identity,[dict(self.case,_text=body,**kwargs)])
    def test_select_current_delivery_over_historical_rewarded(self):
        out=ranked_suggest(self.identity,[
            dict(self.case,_text="Example Reader introduced rewarded video ads to improve ad revenue.",date=(date.today()-timedelta(days=500)).isoformat(),source="https://example.com/historical"),
            dict(self.case,_text="Example Reader's current priority is improving ad load time and ad fill.")])
        self.assertEqual(out["objective"]["family"],"performance")
        self.assertIn("lightweight",out["linkedin_opener"])
        self.assertIn("ad load time",out["decision"]["validation"])
        self.assertTrue(out["decision"]["competing_strategies"])
        self.assertEqual(out["decision"]["evidence_strength"],"Current dated exact-app objective")
    def test_paid_constraint(self):
        out=self.rank("Example Reader's current priority is protecting subscription conversion while increasing ad revenue.")
        self.assertEqual(out["objective"]["family"],"purchase")
        self.assertIn("free-tier",out["linkedin_opener"])
        self.assertIn("total revenue",out["decision"]["validation"])
    def test_floor_not_generic_mediation(self):
        out=self.rank("Example Reader's key objective is improving ad revenue through price floors.")
        self.assertEqual(out["objective"]["family"],"floor")
        self.assertIn("existing floors",out["linkedin_opener"])
        self.assertIn("fill",out["decision"]["validation"])
    def test_country_scope(self):
        self.assertFalse(current_objectives(dict(self.case,_text="Other App's current priority is regional advertiser demand."),self.identity))
    def test_not_current_statement(self):
        for body in ("Example Reader previously focused on ad fill and the challenge was resolved.","Example Reader's current priority is not a priority anymore: ad fill.","Example Reader improved ad fill significantly."):
            self.assertFalse(current_objectives(dict(self.case,_text=body),self.identity))
    def test_source_guard(self):
        body="Example Reader's current priority is regional ad demand."
        for flags in ({"partner_case":True},{"first_party":False},{"exact_app":False},{"context_only":True},{"read_mode":"search preview"},{"date":""},{"date":(date.today()-timedelta(days=181)).isoformat()}):
            self.assertFalse(current_objectives(dict(self.case,_text=body,**flags),self.identity))
    def test_reviewed_or_privacy_link_cannot_authorize_publisher_attribution(self):
        body="Example Reader's current priority is regional ad demand."
        for url in ("https://thirdparty.example/commercial","https://privacy.example/app","https://example.com.evil.org/app"):
            i=dict(self.identity,website_links=self.identity["website_links"]+[{"role":"privacy","url":"https://privacy.example/app"}])
            self.assertFalse(current_objectives(dict(self.case,_text=body,source=url),i))

    def test_regional_signal(self):
        out=self.rank("Example Reader's current priority is expanding regional advertiser demand.")
        self.assertEqual(out["objective"]["family"],"regional")
        self.assertNotIn("India",out["linkedin_opener"])
    def test_no_repeat_vendor_research_data(self):
        out=self.rank("Example Reader's current priority is improving ad fill.")
        self.assertEqual(out["objective"]["family"],"auction")
        self.assertNotIn("AppGoblin",out["linkedin_opener"])
        self.assertIn("brand, agency and programmatic",out["linkedin_opener"])
    def test_joint_hypothesis_prefers_performance_when_independent_reviews_converge(self):
        from test_pitch_selection import trend
        ag={"source":"https://appgoblin.info/apps/example.reader","summaries":{
            "summary":{"metrics":{"Estimated monthly ad revenue (USD)":640,"Estimated monthly IAP revenue (USD)":360}},
            "weekly_global_estimates":{"weeks":trend()},
            "sdk_scan":{"detections":{},"ad_vendor_count":12}}}
        out=ranked_suggest(dict(self.identity,review_keywords=["lag"]),[],ag)
        self.assertEqual(out["angle"],"Converging yield and performance signals")
        self.assertIn("lightweight",out["linkedin_opener"])
        self.assertIn("load time",out["decision"]["validation"])
        self.assertIn("purchase conversion",out["decision"]["validation"])
        self.assertNotIn("AppGoblin",out["linkedin_opener"])
        self.assertNotIn("lag",out["linkedin_opener"])
        other=ranked_suggest(self.identity,[],ag)
        self.assertNotEqual(other["angle"],out["angle"])
if __name__=="__main__":unittest.main()
