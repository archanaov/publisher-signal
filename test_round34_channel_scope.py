import unittest,os
from unittest.mock import patch
from case_actions import app_channel_scope
from pitch import ranked_suggest
from signal_engine import Desk
from public_google import GooglePublic
ID="com.ninegag.android.app"
APP="9GAG"
BASE="https://play.google.com/store/apps/details?id="+ID
I=dict(app=APP,publisher="9GAG",store_id=ID,source=BASE,ads_disclosed=True,iap_disclosed=True)
WEB=dict(source="https://pubmatic.com/case-studies/9gag-openwrap-case-study/",title="9GAG OpenWrap case study",_text="9GAG tested a wrapper across desktop and mobile web inventory. The web header bidding experiment improved ad revenue by 36% and net RPM per pageview by 37%.",exact_app=True,partner_case=True,monetization=True,acquisition=False,read_mode="page text",date="2021-01-01",scope=APP)
NATIVE=dict(WEB,source="https://pubmatic.com/case-studies/how-a-popular-social-media-platform-is-improving-in-app-monetization-with-pubmatics-openwrap-sdk/",title="A social platform grows in-app monetization with an SDK",_text="9GAG integrated the OpenWrap SDK for in-app monetization. The platform added bidding partners. CPM increased by 22%. Open-marketplace revenue grew 51% across Android and iOS apps.")
ANGLE="Historical native app bidding expansion"
class ChannelScope(unittest.TestCase):
    def test_compare(self):
        self.assertEqual(app_channel_scope(WEB,I),"web_only")
        self.assertEqual(app_channel_scope(NATIVE,I),"")
        d=ranked_suggest(I,[WEB,NATIVE])
        self.assertEqual(d["angle"],ANGLE,d)
        for n in ("36%","37%","22%","51%"):self.assertNotIn(n,d["linkedin_opener"])
        self.assertIn("Android and iOS",d["decision"]["validation"])
        self.assertNotEqual(ranked_suggest(I,[WEB])["angle"],ANGLE)
        self.assertEqual(app_channel_scope(WEB,dict(app=APP,publisher=APP,source="https://9gag.com")),"")
        self.assertEqual(app_channel_scope(dict(WEB,_text=WEB["_text"]+" In-app monetization is planned."),I),"mixed")
    def test_collector_ui(self):
        class G(GooglePublic):
            def listing(self,ident):return dict(I)
            def cases(self,identity):return []
        def row(c):return dict(url=c["source"],title=c["title"],full_content=c["_text"],excerpts=[c["_text"]])
        class Client:
            def search(self,*args,**kwargs):return {"results":[row(WEB),row(NATIVE)]}
            def fetch(self,*args,**kwargs):return {"results":[row(dict(source=BASE,title=APP+" - Google Play",_text="9GAG\nContains ads\nIn-app purchases"))]}
            def fetch_articles(self,urls,objective):return {"results":[row(c) for c in (WEB,NATIVE) if c["source"] in urls]}
        with patch("public_partner.HUBS",[]),patch("signal_engine.signals",return_value=None):
            r=Desk(lambda:Client(),google_factory=lambda:G(fetch=lambda u:b"")).research(ID,deep=True,economical=True)
        self.assertEqual(r["recommendation"]["angle"],ANGLE,r)
        self.assertTrue(next(e for e in r["evidence"] if e["source"]==WEB["source"])["context_only"])
        from streamlit.testing.v1 import AppTest
        from qa_budget import PublicBudget
        with patch.dict(os.environ,{"PUBLISHER_SIGNAL_PUBLIC_QA":"1"}),patch("signal_engine.Desk.research",return_value=r),patch("qa_budget.PUBLIC_BUDGET",PublicBudget(gap=0)):
            at=AppTest.from_file("streamlit_app.py").run(timeout=30)
            next(w for w in at.text_input if w.label.startswith("Android package")).set_value(ID)
            next(w for w in at.button if w.label=="Research").click().run(timeout=30)
            self.assertFalse(at.exception)
            opener=next(w for w in at.text_area if w.label=="LinkedIn opener (draft only)").value
            self.assertIn("in-app bidding",opener)
            self.assertLessEqual(len(opener),300)
