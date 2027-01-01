"""Public-source case replays distinguish acquisition KPIs from portfolio ad actions."""
import os,unittest
from unittest.mock import patch
from case_actions import portfolio_metric_scope
from pitch import ranked_suggest
from signal_engine import Desk,store_signals
from public_google import GooglePublic

# Paraphrased factual excerpts, not transcriptions. Primary cases reviewed Jan 1.
DATA=[
("and.lihuhu.mahjongtriple3d","Mahjong Triple 3D - Tile Match","LIHUHU PTE. LTD.","https://unity.com/resources/lihuhu-games",
 "How Lihuhu increased install CVR and ARPDAU",
 "Lihuhu, a Singapore studio, managed user acquisition and monetization for its games.\n"
 "Lihuhu tested different ROAS campaigns. Mahjong Triple 3D (+29%), Match Triple Ball (+42%) and Match Pair 3D (+35%) had D7 ad revenue ROAS gains on iOS.\n"
 "The studio uses opt-in rewarded ads to help players progress through games.\n"
 "The team spent considerable time managing waterfalls. They applied Unity Ads bidding to almost the whole portfolio, with resource savings and a 10% lift in ARPDAU.\n"
 "The team reduced ad operations time through LevelPlay A/B testing.",
 "Historical publisher auction efficiency"),
("com.battlecreek.offroadoutlaws","Offroad Outlaws","Battle Creek Games, LLC","https://unity.com/resources/battle-creek-games",
 "Battle Creek Games Increased ROAS and Daily Ad Revenue",
 "Battle Creek Games creates action games like Offroad Outlaws and No Limit Drag Racing.\n"
 "The team provided ad creatives for Offroad Outlaws and No Limit Drag Racing 2, launching UA campaigns on iOS.\n"
 "The studio incorporated rewarded ads for opt-in in-game items. Rewarded ads contributed 10% incremental ad revenue and the studio doubled daily ad revenue.\n"
 "The studio integrated ad networks to expand competition.",
 "Historical publisher reward and demand diversification")]
def replay(record):
    pkg,app,owner,src,title,body,angle=record
    store="https://play.google.com/store/apps/details?id="+pkg
    ident=dict(app=app,publisher=owner,store_id=pkg,source=store,ads_disclosed=True,**store_signals("Complete levels and customize your experience."))
    ident["iap_disclosed"]=True
    c=dict(source=src,title=title,_text=body,exact_app=True,monetization=True,partner_case=True,acquisition=True,date="2025-01-01",read_mode="page text",scope=app)
    return ident,c,angle
class MetricScope(unittest.TestCase):
    def test_independent_examples(self):
        for x in DATA:
            i,c,a=replay(x)
            self.assertEqual(portfolio_metric_scope(c,i),a)
            d=ranked_suggest(i,[c])
            self.assertEqual(d["angle"],a)
            self.assertFalse(d.get("case_exact_app"))
            self.assertNotIn("29%",d["linkedin_opener"])
            self.assertNotIn("10%",d["linkedin_opener"])
    def test_contrasting_exact_mentions_and_guards(self):
        i,c,a=replay(DATA[0])
        for bad in (dict(c,title="Mahjong Triple 3D exact rewarded case"),dict(c,read_mode="search preview"),
                    dict(c,_text=c["_text"]+"\nMahjong Triple 3D implemented rewarded ads and improved its ad revenue."),
                    dict(c,title="Another studio increased ARPDAU"),dict(c,_text=c["_text"].replace("Mahjong Triple 3D","Mahjong Triple 3D II"))):
            self.assertIsNone(portfolio_metric_scope(bad,i))
        self.assertIsNone(portfolio_metric_scope(c,dict(i,publisher="Unrelated LLC")))
        self.assertNotEqual(portfolio_metric_scope(dict(c,_text=c["_text"].replace("10% lift in ARPDAU","no lift in ARPDAU")),i),a)
        self.assertEqual(portfolio_metric_scope(dict(c,_text=c["_text"].replace("resource savings and a 10% lift in ARPDAU","modern tools").replace("reduced ad operations time","tracked ad operations time")),i),"hold")
        self.assertIsNone(portfolio_metric_scope(dict(c,read_mode="search preview"),i))
        self.assertEqual(portfolio_metric_scope(dict(c,read_mode="search preview"),i,allow_preview=True),a)

    def test_actual_collector_and_ui(self):
        for data in DATA:
            i,c,a=replay(data)
            class G(GooglePublic):
                def listing(self,ident):return dict(i)
                def cases(self,identity):return []
            def row(url,title,body):return dict(url=url,title=title,full_content=body,excerpts=[body])
            class Client:
                def search(self,*args,**kw):return {"results":[row(c["source"],c["title"],c["_text"])]}
                def fetch(self,*args,**kw):return {"results":[row(i["source"],i["app"]+" - Google Play",i["publisher"]+"\nContains ads\nIn-app purchases\nComplete levels.")]}
                def fetch_articles(self,urls,objective):return {"results":[row(c["source"],c["title"],c["_text"]) for u in urls if u==c["source"]]}
            with patch("public_partner.HUBS",[]),patch("signal_engine.signals",return_value=None):
                r=Desk(lambda:Client(),google_factory=lambda:G(fetch=lambda u:b"")).research(i["store_id"],deep=True,economical=True)
            self.assertTrue(any(e["source"]==c["source"] for e in r["evidence"]),str(r));e=next(e for e in r["evidence"] if e["source"]==c["source"])
            self.assertFalse(e["exact_app"],str(e))
            self.assertEqual(e["portfolio_metric_scope"],a)
            self.assertEqual(r["recommendation"]["angle"],a)
            from streamlit.testing.v1 import AppTest
            from qa_budget import PublicBudget
            with patch.dict(os.environ,{"PUBLISHER_SIGNAL_PUBLIC_QA":"1"}),patch("signal_engine.Desk.research",return_value=r),patch("qa_budget.PUBLIC_BUDGET",PublicBudget(gap=0)):
                at=AppTest.from_file("streamlit_app.py").run(timeout=30)
                next(w for w in at.text_input if w.label.startswith("Android package")).set_value(i["store_id"])
                next(w for w in at.button if w.label=="Research").click().run(timeout=30)
                self.assertFalse(at.exception)
                opener=next(w for w in at.text_area if w.label=="LinkedIn opener (draft only)").value
                self.assertNotIn("29%",opener)
                self.assertIn("earlier work",opener)
