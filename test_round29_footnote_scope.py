"""Paraphrased primary source evidence read Jan 1; offline collector and UI."""
import os,unittest
from unittest.mock import patch
from case_actions import footnote_banner_scope
from pitch import ranked_suggest
from signal_engine import Desk
from public_google import GooglePublic

URL="https://admin.corpsite.pubmatic.com/case-studies/hungry-studio-accesses-unique-brand-demand-with-pubmatic-openwrap-sdk/"
TITLE="Hungry Studio accesses unique brand demand with OpenWrap SDK"
BODY=("Hungry Studio develops casual games including Block Blast! The publisher had difficulty growing banner advertising revenue. "
      "The studio implemented an auction SDK to access distinct brand demand. "
      "The results include improved banner revenue and reduced manual waterfall work.\n"
      "8%\nIncrease on\nbanner ARPDAU^{1}\n10%\nIncrease on\nbanner eCPM^{1}\nTop 3 banner revenue source^{2}\n"
      "^{1}Hungry Studio internal data, Block Blast! Android, September to October 2023\n"
      "^{2}Hungry Studio internal data, Block Blast! Android, November 2023")
ANGLE="Historical app-specific banner brand demand"
def ident(app="Block Blast!",pkg="com.block.juggle",source=None,publisher="HungryStudio"):
    return dict(app=app,publisher=publisher,store_id=pkg,source=source or "https://play.google.com/store/apps/details?id="+pkg,
                ads_disclosed=True,iap_disclosed=True,category="Puzzle",product_features={})
def case(body=BODY,**kw):
    return dict(dict(source=URL,title=TITLE,_text=body,read_mode="page text",partner_case=True,exact_app=True,monetization=True,scope="Block Blast!",date=""),**kw)
def research(i):
    class G(GooglePublic):
        def listing(self,pkg):return dict(i)
        def cases(self,identity):return []
    def row(url,title,body):return dict(url=url,title=title,full_content=body,excerpts=[body])
    class C:
        def search(self,*a,**k):return {"results":[row(URL,TITLE,BODY)]}
        def fetch(self,*a,**k):return {"results":[row(i["source"],i["app"]+" - Google Play",i["publisher"]+"\nContains ads\nIn-app purchases\nOffline puzzle.")]}
        def fetch_articles(self,urls,objective):return {"results":[row(URL,TITLE,BODY) for u in urls if u==URL]}
    with patch("public_partner.HUBS",[]),patch("signal_engine.signals",return_value=None):
        return Desk(lambda:C(),google_factory=lambda:G(fetch=lambda u:b"")).research(i["store_id"],deep=True,economical=True)
class FootnoteScope(unittest.TestCase):
    def test_exact_title_and_platform(self):
        self.assertEqual(footnote_banner_scope(case(),ident()),ANGLE)
        r=ranked_suggest(ident(),[case()])
        self.assertEqual(r["angle"],ANGLE)
        self.assertNotIn("8%",r["linkedin_opener"])
        self.assertIn("banner",r["linkedin_opener"])
    def test_sibling_platform_and_ambiguous(self):
        for i in (ident("Block Blast Lite","com.blockblast.lite"),ident(source="https://apps.apple.com/us/app/block-blast/id123456789")):
            self.assertEqual(footnote_banner_scope(case(),i),"hold")
            self.assertNotEqual(ranked_suggest(i,[case()])["angle"],ANGLE)
        self.assertEqual(footnote_banner_scope(case(BODY.replace("banner eCPM^{1}","banner eCPM^{3}")),ident()),"hold")
        self.assertEqual(footnote_banner_scope(case(BODY.replace("implemented","plans to implement")),ident()),"hold")
        self.assertIsNone(footnote_banner_scope(case(read_mode="search preview"),ident()))
        self.assertIsNone(footnote_banner_scope(case(),ident(publisher="Other Studio")))
    def test_collector_and_ui(self):
        from streamlit.testing.v1 import AppTest
        from qa_budget import PublicBudget
        for i,wanted in ((ident(),ANGLE),(ident("Block Blast Lite","com.blockblast.lite"),"hold")):
            r=research(i)
            matches=[e for e in r["evidence"] if e["source"]==URL]
            if wanted==ANGLE:self.assertEqual(len(matches),1)
            for e in matches:
                self.assertEqual(e.get("footnote_banner_scope"),wanted,e)
                self.assertEqual(e["exact_app"],wanted==ANGLE)
            self.assertEqual(r["recommendation"]["angle"]==ANGLE,wanted==ANGLE)
            with patch.dict(os.environ,{"PUBLISHER_SIGNAL_PUBLIC_QA":"1"}),patch("signal_engine.Desk.research",return_value=r),patch("qa_budget.PUBLIC_BUDGET",PublicBudget(gap=0)):
                at=AppTest.from_file("streamlit_app.py").run(timeout=30)
                next(w for w in at.text_input if w.label.startswith("Android package")).set_value(i["store_id"])
                next(w for w in at.button if w.label=="Research").click().run(timeout=30)
                self.assertFalse(at.exception)
                opener=next(w for w in at.text_area if w.label=="LinkedIn opener (draft only)").value
                self.assertEqual("earlier work on growing banner yield" in opener,wanted==ANGLE)
                self.assertNotIn("8%",opener)

if __name__=="__main__":unittest.main()
