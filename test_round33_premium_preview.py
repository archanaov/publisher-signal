import os,unittest
from unittest.mock import patch
from signal_engine import Desk
from multi_case_scope import multi_scope
from case_actions import action_candidates

URL="https://admob.google.com/home/resources/bgnmobi-increases-ad-revenue-sixty-percent-admob-firebase/"
TITLE="BGNmobi grows advertising revenue through ad format experiments"
OWNER="BGN CAPITAL"
ID="com.burakgon.dnschanger"
APP="DNS Changer"
POLICY="https://apps.bgn.capital/privacy.html"
POLTEXT="Applications include App Lock (com.martianmode.applock) and DNS Changer (com.burakgon.dnschanger).\nLegal Company Name: ALİ BURAK GÖNCÜ BGN CAPİTAL"
BODY=("Burak Göncü, Founder and CEO of BGNmobi, described experiments on App Locker, DNS Changer, and other apps.\n\n"
      "BGNmobi used native ads in AppLocker. It ran an experiment with native ads versus banner ads. Banner ad revenue grew by 60%.\n\n"
      "AppLocker's lock screen has short dwell. The team attributed the result to faster load time for banner ads.\n\n"
      "The company tested app open ads across the portfolio, with a 15% revenue gain.\n\n"
      "The developer focused on non-paying users on its DNS Charger app. After users closed the subscription screen, half were offered rewarded ads for premium features for a limited time. The other half got no offer.\n\n"
      "Rewarded ads increased overall revenue by up to 5% and retention stayed stable. This is ad and subscription revenue combined.")
ANGLE="Historical temporary premium rewarded access"
def research(narrow=False):
    store="https://play.google.com/store/apps/details?id="+ID
    def row(url,title,body):return dict(url=url,title=title,full_content=body,excerpts=[body])
    listing=f"[{OWNER}](https://play.google.com/store/apps/dev?id=1234)\nContains ads\nIn-app purchases\n\nDNS Changer connects to DNS servers.\n[Privacy Policy]({POLICY})"
    class Client:
        def search(self,objective,queries):
            if "exact official Google Play" in objective:return {"results":[row(store,APP+" - Apps on Google Play",listing)]}
            if narrow and not any(' "rewarded ads" site:admob.google.com/home/resources/' in q and APP in q for q in queries):return {"results":[]}
            return {"results":[row(URL,TITLE,BODY)]}
        def fetch(self,*args,**kwargs):return {"results":[row(store,APP+" - Apps on Google Play",listing)]}
        def fetch_articles(self,urls,objective):
            return {"results":[row(x,TITLE,BODY) if x==URL else row(x,"Privacy policy",POLTEXT) if x==POLICY else row(x,APP+" - Apps on Google Play",listing) for x in urls if x in {URL,POLICY,store}]}
    with patch("signal_engine.signals",return_value=None),patch("public_partner.HUBS",[]):
        return Desk(lambda:Client()).research(ID,deep=True,economical=narrow)
class PreviewCase(unittest.TestCase):
    def test_scope(self):
        i=dict(app=APP,publisher=OWNER)
        def scope(b=BODY,rows=[dict(_text=POLTEXT)]):return multi_scope(i,TITLE,b,rows,ID)
        self.assertIn("subscription revenue combined",scope())
        self.assertNotIn("banner",scope())
        self.assertNotIn("app open",scope())
        self.assertEqual(scope(rows=[]),"")
        self.assertFalse(scope(BODY.replace("DNS Charger app","DNS Charger Pro app")))
        self.assertFalse(scope(BODY.replace("half were","some were").replace("The other half got no offer.","")))
        self.assertFalse(scope(BODY.replace("Rewarded ads increased","Another app's rewarded ads increased")))
        rival=multi_scope(dict(app="App Lock: Fingerprint, Pattern",publisher=OWNER),TITLE,BODY,[dict(_text=POLTEXT)],"com.martianmode.applock")
        self.assertIn("banner",rival)
        self.assertNotIn("premium features",rival)
    def test_collector(self):
        r=research()
        self.assertEqual(r["recommendation"]["angle"],ANGLE,r["recommendation"])
        self.assertIn("including subscriptions",r["recommendation"]["decision"]["validation"])
        self.assertNotIn("60%",r["recommendation"]["opener"])
    def test_exact_app_discovery_without_current_owner_label(self):
        r=research(narrow=True)
        self.assertEqual(r["recommendation"]["angle"],ANGLE,r)
        self.assertLessEqual(r["searches"],research()["searches"])
        self.assertTrue(any(e["source"]==URL and e["exact_app"] for e in r["evidence"]))
    def test_streamlit(self):
        from streamlit.testing.v1 import AppTest
        from qa_budget import PublicBudget
        r=research()
        with patch.dict(os.environ,{"PUBLISHER_SIGNAL_PUBLIC_QA":"1"}),patch("signal_engine.Desk.research",return_value=r),patch("qa_budget.PUBLIC_BUDGET",PublicBudget(gap=0)):
            at=AppTest.from_file("streamlit_app.py").run(timeout=30)
            next(w for w in at.text_input if w.label.startswith("Android package")).set_value(ID)
            next(w for w in at.button if w.label=="Research").click().run(timeout=30)
            self.assertFalse(at.exception)
            opener=next(w for w in at.text_area if w.label=="LinkedIn opener (draft only)").value
            self.assertIn("premium",opener)
            self.assertLessEqual(len(opener),300)
            for phrase in ("60%","15%","5%","banner","AdMob"):
                self.assertNotIn(phrase,opener)
