"""Public case and exact store replays; archived facts paraphrased."""
import os,unittest
from unittest.mock import patch
from signal_engine import Desk
from case_actions import portfolio_metric_scope
from public_google import GooglePublic

CASE="https://pubmatic.com/case-studies/pubmatic-delivers-27percent-cpm-uplift-for-dwango/"
TITLE="PubMatic delivers 27% CPM uplift for Dwango"
BODY="""Niconico Douga, operated by Dwango, is a social video platform.
Dwango used ads, subscriptions and IAP. The publisher sought unique brand demand after its ad revenue had stagnated. The lightweight SDK integrated with current mediation.
The team gained access to premium brand spend and reduced workforce needed for ad monetization.
Overall CPM increased 27%; overall revenue increased 11%; programmatic eCPM increased 17%; programmatic revenue increased 14%.
Dwango data covers 3 weeks before and after integration."""
ANGLE="Historical publisher brand-demand efficiency"
def replay(sister=False):
    pkg="jp.co.dwango.nicocas" if sister else "jp.nicovideo.android"
    app="ニコニコ生放送 ライブ配信" if sister else "ニコニコ動画-アニメ、映画、ボカロが見放題の動画配信アプリ"
    alias="Niconico Live Broadcasting is a live streaming app" if sister else "Nico Nico Douga is a video app"
    store="https://play.google.com/store/apps/details?id="+pkg
    description=f"[株式会社ドワンゴ](https://play.google.com/store/apps/dev?id=12345678)\nContains ads\nIn-app purchases\n## About this app\n{alias} for watching movies and shows.\nPremium member benefits include viewing without ads.\n## About the developer\nDWANGO CO., LTD.\n"
    def row(url,title,body):return dict(url=url,title=title,full_content=body,excerpts=[body])
    class G(GooglePublic):
        def listing(self,ident):return None
        def cases(self,identity):return []
    class Client:
        def search(self,objective,*args,**kw):
            if "exact official Google Play" in objective:return {"results":[row(store,app+" - Apps on Google Play",description)]}
            return {"results":[row(CASE,TITLE,BODY)]}
        def fetch(self,*args,**kw):return {"results":[row(store,app+" - Apps on Google Play",description)]}
        def fetch_articles(self,urls,objective):return {"results":[row(CASE,TITLE,BODY) for u in urls if u==CASE]}
    with patch("public_partner.HUBS",[]),patch("signal_engine.signals",return_value=None):
        return Desk(lambda:Client(),google_factory=lambda:G(fetch=lambda u:b"")).research(pkg,deep=True,economical=True)

class LocalizedBrandYield(unittest.TestCase):
    def test_actual_collector_distinct_products(self):
        r=replay()
        self.assertEqual(r["identity"]["store_self_name"],"Nico Nico Douga")
        e=next(e for e in r["evidence"] if e["source"]==CASE)
        self.assertFalse(e["exact_app"])
        self.assertEqual(e["portfolio_metric_scope"],ANGLE)
        self.assertEqual(r["recommendation"]["angle"],ANGLE)
        self.assertIn("overall CPM separately from programmatic eCPM",r["recommendation"]["decision"]["validation"])
        self.assertNotIn("27%",r["recommendation"]["linkedin_opener"])
        self.assertNotIn("OpenWrap",r["recommendation"]["linkedin_opener"])
        s=replay(True)
        self.assertNotEqual(s["recommendation"]["angle"],ANGLE)
        self.assertTrue(all(not e["exact_app"] for e in s["evidence"] if e["source"]==CASE))
    def test_scope_guards(self):
        r=replay();i=r["identity"];c=dict(next(e for e in r["evidence"] if e["source"]==CASE),_text=BODY)
        self.assertIsNone(portfolio_metric_scope(dict(c,read_mode="search preview"),i))
        self.assertIsNone(portfolio_metric_scope(c,dict(i,store_legal_owner="Other Co., Ltd.")))
        self.assertIsNone(portfolio_metric_scope(c,dict(i,store_legal_source="https://example.com")))
        self.assertNotEqual(portfolio_metric_scope(dict(c,_text=BODY.replace("programmatic eCPM increased 17%","programmatic eCPM was not measured")),i),ANGLE)
        self.assertEqual(portfolio_metric_scope(c,dict(i,store_self_name="Niconico Live Broadcasting")),"hold")
        raw=BODY.replace("Overall CPM increased 27%; overall revenue increased 11%; programmatic eCPM increased 17%; programmatic revenue increased 14%.","### 27%\n\n##### Overall\nCPM\n\n### 11%\n\n##### Overall\nRevenue\n\n### 17%\n\n##### Programmatic\neCPM\n\n### 14%\n\n##### Programmatic\nRevenue")
        self.assertEqual(portfolio_metric_scope(dict(c,_text=raw),i),ANGLE)
        self.assertEqual(portfolio_metric_scope(dict(c,_text=BODY.replace("programmatic eCPM increased","programmatic eCPM declined")),i),"hold")
    def test_actual_ui(self):
        from streamlit.testing.v1 import AppTest
        from qa_budget import PublicBudget
        r=replay()
        with patch.dict(os.environ,{"PUBLISHER_SIGNAL_PUBLIC_QA":"1"}),patch("signal_engine.Desk.research",return_value=r),patch("qa_budget.PUBLIC_BUDGET",PublicBudget(gap=0)):
            at=AppTest.from_file("streamlit_app.py").run(timeout=30)
            next(w for w in at.text_input if w.label.startswith("Android package")).set_value(r["identity"]["store_id"])
            next(w for w in at.button if w.label=="Research").click().run(timeout=30)
            self.assertFalse(at.exception)
            opener=next(w for w in at.text_area if w.label=="LinkedIn opener (draft only)").value
            self.assertIn("brand demand",opener)
            self.assertNotIn("27%",opener)
