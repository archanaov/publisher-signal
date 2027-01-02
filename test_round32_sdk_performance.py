"""Independent case replay with synthetic paraphrases, no provider requests."""
import os,unittest
from unittest.mock import patch
from public_google import GooglePublic
from signal_engine import Desk,partner_named_app_case
from case_actions import sdk_performance_migration

PKG="at.ner.lepsWorld3Plus"
STORE="https://play.google.com/store/apps/details?id="+PKG
APP="Lep's World 3"
OWNER="nerByte GmbH"
URL="https://admob.google.com/home/resources/nerbyte-boosts-performance-and-app-stability-with-next-gen-gma-sdk-integration/"
TITLE="nerByte improved performance and stability with GMA Next-Gen SDK"
BODY=("nerByte is a mobile game developer located in Austria. The studio sought better stability and smaller Android packages. "
      "After a successful traffic-subset test, nerByte completed rollout of their Lep’s World 3 app version using the GMA Next-Gen SDK. "
      "Results:\n33%\nImprovement in app stability\n50%\nReduction in slow cold starts compared with the previous SDK. "
      "The migration took under a day. Internal data from 2025.")
IDENT=dict(app=APP,publisher=OWNER,store_id=PKG,source=STORE,ads_disclosed=True,iap_disclosed=True,category="Platformer")
ANGLE="Historical ad-SDK performance migration"
def research():
    def row(u,t,b):return dict(url=u,title=t,full_content=b,excerpts=[b])
    class G(GooglePublic):
        def listing(self,ident):return dict(IDENT)
        def cases(self,ident):return []
    class Client:
        def search(self,*a,**kw):return {"results":[row(URL,TITLE,BODY)]}
        def fetch(self,*a,**kw):return {"results":[row(STORE,APP+" - Google Play",OWNER+"\nContains ads\nIn-app purchases\nApp listing.")]}
        def fetch_articles(self,urls,objective):return {"results":[row(URL,TITLE,BODY) for u in urls if u==URL]}
    with patch("public_partner.HUBS",[]),patch("signal_engine.signals",return_value=None):
        return Desk(lambda:Client(),google_factory=lambda:G(fetch=lambda u:b"")).research(PKG,deep=True,economical=True)
class SDKPerformance(unittest.TestCase):
    def test_scope(self):
        self.assertTrue(partner_named_app_case(IDENT,TITLE,BODY,PKG))
        self.assertFalse(sdk_performance_migration(BODY,"Lep's World"))
        self.assertFalse(partner_named_app_case(dict(IDENT,app="Lep's World"),TITLE,BODY,"at.nerbrothers.SuperJump"))
        self.assertFalse(partner_named_app_case(dict(IDENT,publisher="Different Games Oy"),TITLE,BODY,PKG))
    def test_guard(self):
        self.assertTrue(sdk_performance_migration(BODY,APP))
        for b in (BODY.replace("completed rollout","planned rollout"),BODY.replace("GMA Next-Gen SDK","game engine SDK"),BODY.replace("33%","some").replace("50%","some"),BODY.replace("Results:","Results for another game:"),BODY.replace("Lep’s World 3","Lep’s World 2")):
            self.assertFalse(sdk_performance_migration(b,APP),b)
    def test_collector(self):
        r=research()
        self.assertEqual(r["recommendation"]["angle"],ANGLE,r["recommendation"])
        row=next(v for v in r["evidence"] if v["source"]==URL)
        self.assertTrue(row["sdk_performance"])
        self.assertFalse(row["monetization"])
        self.assertIn("not incremental ad revenue",r["recommendation"]["decision"]["validation"])
        self.assertIn("P95 cold-start",r["recommendation"]["decision"]["validation"])
    def test_streamlit(self):
        from streamlit.testing.v1 import AppTest
        from qa_budget import PublicBudget
        r=research()
        with patch.dict(os.environ,{"PUBLISHER_SIGNAL_PUBLIC_QA":"1"}),patch("signal_engine.Desk.research",return_value=r),patch("qa_budget.PUBLIC_BUDGET",PublicBudget(gap=0)):
            at=AppTest.from_file("streamlit_app.py").run(timeout=30)
            next(w for w in at.text_input if w.label.startswith("Android package")).set_value(PKG)
            next(w for w in at.button if w.label=="Research").click().run(timeout=30)
            self.assertFalse(at.exception)
            opener=next(w for w in at.text_area if w.label=="LinkedIn opener (draft only)").value
            self.assertIn("lightweight",opener)
            self.assertLessEqual(len(opener),300)
            for phrase in ("33%", "50%", "GMA", "AdMob"):
                self.assertNotIn(phrase,opener)
