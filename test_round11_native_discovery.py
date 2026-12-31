"""Offline replay of a source-backed compound intervention, not current analytics."""
import unittest
from unittest.mock import patch
from signal_engine import Desk, partner_named_app_case
from case_actions import action_candidates
APP="ClevCalc - Calculator"
OWNER="Cleveni Inc."
ID="com.dencreak.dlcalculator"
URL="https://admob.google.com/home/resources/cleveni-grew-revenue-4x-with-admob-native-ads-and-analytics-for-firebase/"
STORE="https://play.google.com/store/apps/details?id="+ID
TITLE="Cleveni grew revenue 4x with AdMob native ads and analytics for Firebase"
BODY=("Cleveni's ClevCalc is a versatile calculator app. Short sessions meant users seldom discovered its Help Center. "
      "Existing banners in Help Center pages missed the ad revenue targets. "
      "Cleveni tested and implemented redesigned native ads within the Help Center, varying layout, size and ad location. "
      "Alongside the A/B tests, the team launched push notifications to encourage feature discovery. "
      "The notifications targeted users who had not made an in-app purchase or visited the Help Center. "
      "After the native ad rollout and notifications, ad revenue grew nearly fourfold. "
      "Total revenue across ads and IAP increased, and retention and uninstall rates did not deteriorate.")
def case(body=BODY, **kwargs):
    return dict(source=URL,title=TITLE,_text=body,exact_app=True,monetization=True,read_mode="page text",**kwargs)
class NativeDiscovery(unittest.TestCase):
    def test_full_case(self):
        def row(u,t,b):return {"url":u,"title":t,"excerpts":[b]}
        class Client:
            def search(self,objective,queries):
                if "exact official Google Play" in objective:
                    return {"results":[row(STORE,APP+" - Apps on Google Play",f"[{OWNER}](https://play.google.com/store/apps/dev?id=22)\nContains ads\nIn-app purchases. Calculator: calculate efficiently.")]}
                return {"results":[row(URL,TITLE,BODY)]}
            def fetch_articles(self,urls,objective):
                return {"results":[row(URL,TITLE,BODY)] if URL in urls else []}
        with patch("signal_engine.signals",return_value=None):
            r=Desk(lambda:Client()).research(ID,deep=True)
        rec=r["recommendation"]
        self.assertEqual(rec["angle"],"Historical native yield and feature discovery",r["evidence"])
        self.assertEqual(rec["source"],URL)
        self.assertIn("Help Center",rec["opener"])
        self.assertIn("notification",rec["decision"]["validation"])
        self.assertIn("IAP",rec["decision"]["validation"])
    def test_identity(self):
        self.assertTrue(partner_named_app_case(dict(app=APP,publisher=OWNER),TITLE,BODY,ID))
        self.assertFalse(partner_named_app_case(dict(app=APP+" Pro",publisher=OWNER),TITLE,BODY,ID))
        self.assertFalse(partner_named_app_case(dict(app=APP,publisher="Unrelated"),TITLE,BODY,ID))
        self.assertFalse(partner_named_app_case(dict(app=APP,publisher=OWNER),TITLE,BODY.replace("ClevCalc","ClevCalc 2"),ID))
    def test_adversarial(self):
        selected=lambda b: any(x[0]=="Historical native yield and feature discovery" for x in action_candidates(case(b),APP))
        self.assertTrue(selected(BODY))
        self.assertFalse(selected(BODY.replace("tested and implemented","plans to test")))
        self.assertFalse(selected(BODY.replace("launched push notifications","considered push notifications")))
        self.assertFalse(selected(BODY.replace("rolled out","planned").replace("ad revenue grew","ad revenue would grow")))
        self.assertFalse(selected(BODY.replace("the Help Center","another app's Help Center")))
        self.assertFalse(selected(BODY.replace("push notifications","email marketing")))
        self.assertFalse(selected(BODY.replace("ad revenue grew","ad revenue did not grow")))
        self.assertFalse(selected(BODY.replace("launched push notifications","never launched push notifications")))
        self.assertEqual(action_candidates(dict(case(),exact_app=False),APP),[])
        self.assertEqual(action_candidates(dict(case(),read_mode="search snippet"),APP),[])
if __name__=="__main__":unittest.main()
