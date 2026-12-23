import unittest
from signal_engine import normalize, exact_listing, Desk
from unittest.mock import patch

class FakeSearch:
    def __init__(self, responses):
        self.responses=iter(responses)
    def search(self, objective, queries):
        value=next(self.responses, {"results":[]})
        if isinstance(value,Exception):
            raise value
        return value

def choice(url,title,excerpts):
    return {"url":url,"title":title,"excerpts":excerpts}

class TestSignal(unittest.TestCase):
    def test_play_url(self):
        self.assertEqual(normalize("https://play.google.com/store/apps/details?id=foo.bar&hl=en"),"foo.bar")
    def test_ios_url(self):
        self.assertEqual(normalize("https://apps.apple.com/in/app/slug/id123456789"),"123456789")
    def test_reject_fake_store(self):
        with self.assertRaises(ValueError):
            normalize("https://play.google.com.evil.test/store/apps/details?id=foo.bar")
    def test_refuse_mismatched_listing(self):
        fake=FakeSearch([{"results":[choice("https://play.google.com/store/apps/details?id=foo.bar2","Unrelated",[])]}])
        self.assertEqual(Desk(lambda:fake).research("foo.bar")["status"],"identity_unverified")
    @patch("signal_engine.signals")
    def test_search_failure_leaves_appgoblin_lane_available(self,signals):
        signals.return_value={"source":"https://appgoblin.info/apps/foo.bar","summaries":{
          "summary":{"app_name":"Example App","metrics":{"Estimated monthly ad revenue (USD)":500}}}}
        fake=FakeSearch([RuntimeError("HTTP 429")])
        out=Desk(lambda:fake).research("foo.bar")
        self.assertTrue(out["appgoblin_only"])
        self.assertIsNone(out["identity"])
        self.assertIn("currently live",out["pitch"])
        self.assertEqual(out["recommendation"]["level"],"qualification")
        signals.assert_called_once_with("foo.bar")
    def test_provider_failure(self):
        fake=FakeSearch([RuntimeError("HTTP 429")])
        out=Desk(lambda:fake).research("foo.bar")
        self.assertEqual(out["status"],"search_failure")
        self.assertNotIn("contacts",out)
    def test_identity_and_source_type(self):
        fake=FakeSearch([
          {"results":[choice("https://play.google.com/store/apps/details?id=foo.bar","Star Word - Apps on Google Play",["[Star Games](https://play.google.com/store/apps/dev?id=42)\nContains ads"])]},
          {"results":[choice("https://network.test/case-study/a","Case study: Star Games",["Star Games improved user acquisition."]),
           choice("https://network.test/case-study/b","Other studio",["Star Gamesmith improved eCPM."])]}])
        out=Desk(lambda:fake).research("foo.bar")
        self.assertEqual(out["identity"]["publisher"],"Star Games")
        self.assertEqual([x["kind"] for x in out["evidence"]],["Acquisition case"])
        # Search preview alone is a lead, not source-supported growth.
        self.assertNotIn("growing installs",out["pitch"])
        self.assertEqual(out["recommendation"]["level"],"qualification")
        self.assertNotIn("contacts",out)

if __name__=="__main__":
    unittest.main()
