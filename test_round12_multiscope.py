import unittest
from unittest.mock import patch
from signal_engine import Desk
from multi_case_scope import multi_scope
from case_actions import action_candidates
URL="https://admob.google.com/home/resources/bgnmobi-increases-ad-revenue-sixty-percent-admob-firebase/"
TITLE="BGNmobi increases ad revenue with AdMob and Firebase"
BODY=("Burak Göncü, Founder and CEO of BGNmobi, explained their priorities. The developer needed to understand its users on App Locker, DNS Changer, and other apps.\n\n"
      "BGNmobi used native ads in AppLocker. It ran an experiment with native ads versus banner ads. Banner ad revenue grew.\n\n"
      "AppLocker's lock screen has very short dwell. They attributed the experiment's result to faster load time for banner ads.\n\n"
      "The company tested app open ads across its portfolio; it now uses app open ads in seven of its eight apps.\n\n"
      "The developer then focused on non-paying users on its DNS Charger app. Users closed the subscription screen and were offered rewarded ads for limited premium access. Combined subscription and ad revenue increased.")
APP="App Lock: Fingerprint, Pattern"; OWNER="BGN CAPITAL"; ID="com.martianmode.applock"
POLICY="https://apps.bgn.capital/privacy.html"
POLTEXT="Applications include com.martianmode.applock and com.burakgon.dnschanger.\nLegal Company Name: ALİ BURAK GÖNCÜ BGN CAPİTAL\n"
class MultiScopeTest(unittest.TestCase):
    def test_scope_and_continuity(self):
        i=dict(app=APP,publisher=OWNER)
        scoped=multi_scope(i,TITLE,BODY,[dict(_text=POLTEXT)],ID)
        self.assertIn("faster load time",scoped)
        self.assertNotIn("rewarded",scoped)
        self.assertNotIn("app open",scoped)
        self.assertEqual(multi_scope(i,TITLE,BODY,[],ID),"")
        self.assertEqual(multi_scope(i,TITLE,BODY,[dict(_text=POLTEXT.replace("GÖNCÜ","OTHER"))],ID),"")
        self.assertEqual(multi_scope(dict(app="DNS Changer",publisher=OWNER),TITLE,BODY,[dict(_text=POLTEXT)],"com.burakgon.dnschanger"),"")
        self.assertEqual(multi_scope(dict(app="App Lock 2",publisher=OWNER),TITLE,BODY,[dict(_text=POLTEXT)],ID),"")
    def test_complete_collector(self):
        store="https://play.google.com/store/apps/details?id="+ID
        def row(url,title,text):return dict(url=url,title=title,full_content=text,excerpts=[text])
        listing=f"[{OWNER}](https://play.google.com/store/apps/dev?id=1234)\nContains ads\nIn-app purchases\n\nApp Lock protects apps.\n[Privacy Policy]({POLICY})"
        class Client:
            def search(self,objective,queries):
                if "exact official Google Play" in objective:return {"results":[row(store,APP+" - Apps on Google Play",listing)]}
                return {"results":[row(URL,TITLE,BODY)]}
            def fetch(self,*args,**kwargs):return {"results":[row(store,APP+" - Apps on Google Play",listing)]}
            def fetch_articles(self,urls,objective):
                return {"results":[row(x,TITLE,BODY) if x==URL else row(x,"Privacy policy",POLTEXT) if x==POLICY else row(x,APP+" - Apps on Google Play",listing) for x in urls if x in {URL,POLICY,store}]}
        with patch("signal_engine.signals",return_value=None):
            r=Desk(lambda:Client()).research(ID,deep=True)
        self.assertEqual(r["recommendation"]["angle"],"Historical short-dwell banner yield",r.get("evidence"))
        self.assertIn("show rate",r["recommendation"]["decision"]["validation"])
        self.assertNotIn("rewarded",r["recommendation"]["opener"])
if __name__=="__main__":unittest.main()
