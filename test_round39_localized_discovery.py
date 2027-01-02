"""Evidence-replay: localized exact product identity and web conversion scope."""
import os
import unittest
from unittest.mock import patch
from signal_engine import Desk, official_localized_alias, localized_discovery_queries, web_acquisition_scope
from public_google import GooglePublic
from test_round26_localized_brand_yield import CASE,TITLE,BODY,ANGLE

PKG="jp.nicovideo.android"
WEB="https://company.repro.io/press/pr/20250717/"
WEBBODY=(f"Niconico Douga, published by Dwango, has a mobile app. "
         "The web-to-app conversion project reached 120% of its download goal. "
         "The mobile website used a promotional banner to encourage installs. "
         "Monthly unique browsers numbered 22 million across web, not app users. "
         f"Official Android listing: https://play.google.com/store/apps/details?id={PKG}.")
def replay(sibling=False, queries_seen=None):
    pkg="jp.co.dwango.nicocas" if sibling else PKG
    app="ニコニコ生放送-ライブ配信" if sibling else "ニコニコ動画-アニメ、映画、ボカロが見放題の動画配信アプリ"
    alias="Niconico Live Broadcasting" if sibling else "Nico Nico Douga"
    store="https://play.google.com/store/apps/details?id="+pkg
    description=f"[株式会社ドワンゴ](https://play.google.com/store/apps/dev?id=12345678)\nContains ads\nIn-app purchases\n## About this app\n**{alias}** is a video streaming app for watching content.\n## About the developer\n[DWANGO CO., LTD.](https://dwango.co.jp/)\n"
    def row(url,title,body):return dict(url=url,title=title,full_content=body,excerpts=[body])
    class G(GooglePublic):
        def listing(self,ident):return None
        def cases(self,identity):return []
    class Client:
        def search(self,objective,queries):
            if "exact official Google Play" in objective:return {"results":[row(store,app+" - Apps on Google Play",description)]}
            if queries_seen is not None:queries_seen.append(queries)
            wanted='"'+alias+'" "DWANGO" in-app ad monetization case study'
            return {"results":[row(CASE,TITLE,BODY),row(WEB,"Niconico downloads exceed goal",WEBBODY)] if queries and queries[0]==wanted else [row(WEB,"Niconico downloads exceed goal",WEBBODY)]}
        def fetch(self,*args,**kw):return {"results":[row(store,app+" - Apps on Google Play",description)]}
        def fetch_articles(self,urls,objective):
            return {"results":[row(u,TITLE if u==CASE else "Niconico downloads exceed goal",BODY if u==CASE else WEBBODY) for u in urls if u in {CASE,WEB}]}
    with patch("public_partner.HUBS",[]),patch("signal_engine.signals",return_value=None):
        return Desk(lambda:Client(),google_factory=lambda:G(fetch=lambda u:b"")).research(pkg,deep=True,economical=True)

class LocalizedDiscovery(unittest.TestCase):
    def test_exact_store_alias_and_query_priority(self):
        q=[];r=replay(queries_seen=q)
        self.assertEqual(r["identity"]["store_self_name"],"Nico Nico Douga")
        self.assertTrue(any(x[0].startswith('"Nico Nico Douga" "DWANGO"') for x in q))
        self.assertEqual(r["recommendation"]["angle"],ANGLE,r)
        e=next(e for e in r["evidence"] if e["source"]==WEB)
        self.assertTrue(e["context_only"]);self.assertFalse(e["monetization"]);self.assertFalse(e["exact_app"])
        self.assertNotIn("22",r["recommendation"]["linkedin_opener"])
        self.assertNotIn("120%",r["recommendation"]["linkedin_opener"])
        self.assertNotEqual(replay(True)["recommendation"]["angle"],ANGLE)
    def test_source_and_channel_guards(self):
        base="https://play.google.com/store/apps/details?id="+PKG
        ident={"source":base}
        body="## About this app\nNico Nico Douga is a video streaming app.\n## About the developer\nDWANGO CO., LTD."
        row=dict(url=base,_text=body,read_mode="page text")
        self.assertTrue(official_localized_alias(row,ident,PKG))
        for wrong in [dict(row,read_mode="search preview"),dict(row,url=base+".other"),dict(row,_text=body.replace("About this app","Ratings and reviews"))]:
            self.assertFalse(official_localized_alias(wrong,ident,PKG))
        self.assertFalse(localized_discovery_queries(dict(ident,store_legal_source="https://example.com",store_self_name="Nico Nico Douga",store_legal_owner="Dwango")))
        self.assertTrue(web_acquisition_scope(WEBBODY))
        self.assertFalse(web_acquisition_scope(WEBBODY+" The publisher integrated an SDK for in-app ad mediation. In-app ad revenue increased."))
    def test_domain_discovery_without_translated_description(self):
        # Exact Japanese store returned only native title/publisher and public
        # website/privacy anchor; aliases remain search hints, not identity.
        base="https://play.google.com/store/apps/details?id="+PKG
        ident=dict(source=base,store_id=PKG,app="ニコニコ動画",publisher="株式会社ドワンゴ",
                   website_links=[{"role":"website","url":"https://www.nicovideo.jp/"},{"role":"privacy","url":"https://dwango.co.jp/privacy/"}])
        q=localized_discovery_queries(ident)
        self.assertEqual(q,['"nicovideo" in-app mediation SDK brand demand case study','"dwango" in-app mediation SDK brand demand case study'])
        self.assertFalse(localized_discovery_queries(dict(ident,source="https://example.com")))
        self.assertNotIn("store_self_name",ident)
    def test_actual_ui(self):
        from streamlit.testing.v1 import AppTest
        from qa_budget import PublicBudget
        r=replay()
        with patch.dict(os.environ,{"PUBLISHER_SIGNAL_PUBLIC_QA":"1"}),patch("signal_engine.Desk.research",return_value=r),patch("qa_budget.PUBLIC_BUDGET",PublicBudget(gap=0)):
            at=AppTest.from_file("streamlit_app.py").run(timeout=30)
            next(w for w in at.text_input if w.label.startswith("Android package")).set_value(PKG)
            next(w for w in at.button if w.label=="Research").click().run(timeout=30)
            self.assertFalse(at.exception)
            opener=next(w for w in at.text_area if w.label=="LinkedIn opener (draft only)").value
            self.assertIn("brand demand",opener)
            self.assertNotIn("120%",opener)
