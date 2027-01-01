"""A title that shares the publisher brand must not inherit another game's case."""
import os,unittest
from unittest.mock import patch
from case_actions import publisher_title_collision
from signal_engine import Desk,store_signals
from public_google import GooglePublic
from pitch import ranked_suggest
PKG="org.imperiaonline.android.v6"
APP="Imperia Online - Medieval MMO"
STORE="https://play.google.com/store/apps/details?id="+PKG
CASE="https://admob.google.com/home/resources/imperia-online-boosts-ecpm-by-26-point-3-percentage-with-firebase-and-admob/"
TITLE="Imperia Online boosts eCPM by 26.3% with Firebase and AdMob"
BODY=("Imperia Online, a prominent game production company in Southeastern Europe and part of the Stillfront Group, serves a global audience. "
      "To ensure the operational success of SIEGE: WWII, Imperia Online sought to improve ad monetization. They used Firebase to understand game events and ad engagement. "
      "The team identified user segments and optimized ad placements and ad content, improving user retention and eCPM. "
      "The publisher reported its ad strategy for SIEGE: WWII, resulting in a 26.3% increase in eCPM. Publisher results 2025.")
I=dict(app=APP,publisher="Imperia Online JSC",store_id=PKG,source=STORE,ads_disclosed=True,
       **store_signals("Build an empire, join alliances and compete in tournaments."))
I["iap_disclosed"]=True
def case(body=BODY,**kwargs):
    c=dict(title=TITLE,source=CASE,scope="Imperia Online",exact_app=True,monetization=True,
           partner_case=True,read_mode="page text",_text=body,date="2025-11-01")
    c.update(kwargs)
    return c
class PublisherCollision(unittest.TestCase):
    def test_target_not_publisher(self):
        self.assertTrue(publisher_title_collision(case(),I))
        r=ranked_suggest(I,[case()])
        self.assertFalse(r.get("case_exact_app"))
        self.assertNotIn("SIEGE",r["linkedin_opener"])
        self.assertNotIn("26.3",r["linkedin_opener"])
    def test_conservative_holds(self):
        for c in (case(BODY.replace("SIEGE: WWII","Imperia Online")),
                  case(BODY.replace("SIEGE: WWII, resulting","Royal Quest, resulting")),
                  case(BODY.replace("game production company","community")),
                  case(BODY,read_mode="search preview"),
                  case(BODY,partner_case=False)):
            self.assertFalse(publisher_title_collision(c,I))
        self.assertFalse(publisher_title_collision(case(),dict(I,app="SIEGE: World War II",store_id="com.simutronics.b17")))
    def test_actual_collector(self):
        class G(GooglePublic):
            def listing(self,ident):return dict(I)
            def cases(self,identity):return []
        def row(url,title,body):return dict(url=url,title=title,full_content=body,excerpts=[body])
        class Client:
            def search(self,*a,**k):return {"results":[row(CASE,TITLE,BODY)]}
            def fetch(self,*a,**k):return {"results":[row(STORE,APP+" - Google Play","Imperia Online JSC\nContains ads\nIn-app purchases\nBuild a medieval empire.")]}
            def fetch_articles(self,urls,objective):return {"results":[row(CASE,TITLE,BODY) for u in urls if u==CASE]}
        with patch("public_partner.HUBS",[]),patch("signal_engine.signals",return_value=None):
            r=Desk(lambda:Client(),google_factory=lambda:G(fetch=lambda u:b"")).research(PKG,deep=True,economical=True)
        evidence=next(x for x in r["evidence"] if x["source"]==CASE)
        self.assertTrue(evidence["context_only"],str(evidence))
        self.assertFalse(evidence["exact_app"])
        self.assertNotIn("26.3",r["recommendation"]["linkedin_opener"])
        self.assertFalse(r["recommendation"].get("case_exact_app"))
    def test_actual_streamlit_entry(self):
        from streamlit.testing.v1 import AppTest
        from qa_budget import PublicBudget
        d=ranked_suggest(I,[case()])
        r=dict(input=PKG,identity=I,recommendation=d,pitch=d["opener"],errors=[],evidence=[],searches=0,elapsed_sec=0)
        with patch.dict(os.environ,{"PUBLISHER_SIGNAL_PUBLIC_QA":"1"}),patch("signal_engine.Desk.research",return_value=r),patch("qa_budget.PUBLIC_BUDGET",PublicBudget(gap=0)):
            at=AppTest.from_file("streamlit_app.py").run(timeout=30)
            next(w for w in at.text_input if w.label.startswith("Android package")).set_value(PKG)
            next(w for w in at.button if w.label=="Research").click().run(timeout=30)
            self.assertFalse(at.exception)
            self.assertNotIn("26.3",next(w for w in at.text_area if w.label=="LinkedIn opener (draft only)").value)
