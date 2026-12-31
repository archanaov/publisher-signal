import unittest
from opportunity_reasoning import compare_opportunities

class ComparisonTest(unittest.TestCase):
    def test_exact_case_beats_unverified_auction(self):
        chosen={"angle":"Historical rewarded placement", "case_exact_app":True}
        alternative={"angle":"Improve auction yield", "source":"https://example.org/store"}
        result=compare_opportunities([chosen, alternative],chosen)
        self.assertEqual(len(result),1)
        self.assertIn("exact app",result[0]["reason"])
        self.assertIn("compatible mediation",result[0]["reason"])
        self.assertNotIn("proven uplift",result[0]["reason"])

    def test_cached_case_is_labeled_and_distinct(self):
        chosen={"angle":"Current publisher objective", "objective":{"family":"performance"}}
        alt={"angle":"Historical app-open frequency cap", "case_exact_app":True, "cached_historical_case":True}
        result=compare_opportunities([chosen,alt,dict(alt,angle="Historical native placement")],chosen)
        self.assertEqual(len(result),1)
        self.assertIn("not re-read today",result[0]["evidence"])
        self.assertIn("preserve frequency",result[0]["reason"])

    def test_model_not_claimed_actual_gap(self):
        chosen={"angle":"Converging yield and performance signals","joint_hypothesis":True}
        alt={"angle":"Regional advertiser coverage"}
        result=compare_opportunities([chosen,alt],chosen)[0]
        self.assertIn("Neither establishes",result["reason"])
        self.assertIn("country-level eligible traffic",result["reason"])

    def test_qualification_instead_of_pitch(self):
        chosen={"angle":"Current bid competition"}
        alt={"angle":"Free-tier purchase protection","level":"qualification"}
        result=compare_opportunities([chosen,alt],chosen)[0]
        self.assertEqual(result["evidence"],"Qualification needed")
        self.assertIn("confirmation of eligible inventory",result["reason"])

if __name__=="__main__":unittest.main()
