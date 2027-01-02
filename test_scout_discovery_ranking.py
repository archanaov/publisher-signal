"""Reported growth and launch are evidence priority, not verified audience."""
import os,tempfile,time,unittest
from datetime import date,timedelta
from hashlib import pbkdf2_hmac
from unittest.mock import patch
from urllib.parse import urlsplit
import gtm_scout_core as core,gtm_scout_feed as f,gtm_scout_tab as tab
import scout_discovery as d,scout_priority as priority,scout_shared as shared
from test_scout_discovery_resume import RSS,A,B,bundle,store,listing,rss,Net,request_store
from test_scout_auto import app_brief
from test_scout_shared import Fixture

def growth_article(i):return f'<main><p>Example App {i} monthly active users grew by 40%.</p><a href="{store(i)}">Download</a></main>'
def generic_article(i):return f'<main><p>Example App {i} offers programmatic advertising.</p><a href="{store(i)}">Download</a></main>'

class DiscoveryRank(unittest.TestCase):
    def test_exact_actual_classification_only(self):
        day=date.today().isoformat();name="Example App"
        for text in ("Example App monthly active users grew by 40%.","Example App grew its downloads by 12.5%."):
            self.assertEqual(d.discovery_event(text,name,day),"reported_numeric_growth")
        self.assertEqual(d.discovery_event("Example App officially launched.",name,day),"reported_launch")
        for text in ("Example App plans to grow downloads 40%.","Example App installs fell by 40%.","Example App downloads grew by 0%.",
                      "Example App, another app's downloads grew by 40%.","Example App downloads grew by 40% in 2020.",
                      "Example App downloads grew 40% years ago.","Example App launched a new feature.",
                      "Example App launched its paid plan.","Example App will launch.","Example App has 5000 downloads."):
            self.assertEqual(d.discovery_event(text,name,day),"",text)
    def test_stale_and_sibling_claims_cannot_even_create_generic_discovery(self):
        day=date.today().isoformat()
        for text in ("Example App downloads grew 20% last year.",
                     "Example App previously rolled out rewarded ads.",
                     "Example App Pro downloads grew 20%.",
                     "Example App: Premium launched.",
                     "Example App 2 grew its downloads by 15%.",
                     "Example App launched in 2019."):
            self.assertEqual(d.scoped_signal(text,"Example App",day),"",text)
            self.assertEqual(d.discovery_event(text,"Example App",day),"",text)
        self.assertEqual(d.scoped_signal("Example App 2 launched.","Example App 2",day),"launched")
        self.assertEqual(d.discovery_event("Example App 2 launched.","Example App 2",day),"reported_launch")

    def test_explicit_calendar_dates_across_year_boundary(self):
        day="2027-01-01"; name="Example App"
        for when in ("December 20, 2026","20 Dec 2026","Dec. 20th, 2026","2026-12-20","2026-12-02"):
            text=f"{name} downloads grew by 20% on {when}."
            self.assertTrue(d.scoped_signal(text,name,day),text)
            self.assertEqual(d.discovery_event(text,name,day),"reported_numeric_growth",text)
        for when in ("December 1, 2026","2026","last year","2027-01-02","2027-02-31","2026-12-32","12/20/2026","2026/12/20","January 2026","December 20, 2025"):
            text=f"{name} downloads grew by 20% on {when}."
            self.assertEqual(d.scoped_signal(text,name,day),"",text)
            self.assertEqual(d.discovery_event(text,name,day),"",text)
        for text in ("Example App Pro launched on December 20, 2026.",
                     "Example App will launch on December 20, 2026.",
                     "Example App previously launched on December 20, 2026.",
                     "Example App grew its downloads by 20% on December 20, 2026 versus 2025.",
                     "Example App launched in 2020 on December 20, 2026."):
            self.assertEqual(d.scoped_signal(text,name,day),"",text)
            self.assertEqual(d.discovery_event(text,name,day),"",text)
        # A source can remain within 30 days while the event falls out.
        text="Example App officially launched on December 20, 2026."
        self.assertEqual(d.discovery_event(text,name,day,"2027-01-20"),"")
        self.assertEqual(d.scoped_signal(text,name,day,"2027-01-20"),"")
        self.assertEqual(d.discovery_event(text,name,day,"2027-01-19"),"reported_launch")
        self.assertEqual(d.scoped_details(text,name,day),("launched","2026-12-20"))
        card=f.make_card("Verified app discovery","test","Company",A,day,publication_date=day,signal_event_date="2026-12-20",bundle=bundle(1),store=store(1),programmatic_evidence=store(1),discovery_event="reported_launch")
        self.assertTrue(f.fresh_signal(card,date(2027,1,19)))
        self.assertFalse(f.fresh_signal(card,date(2027,1,20)))
        self.assertEqual(priority.age(card,date(2027,1,1)),12)
        self.assertEqual(priority.age(card,date(2027,1,20)),31)

    def test_run_today_recent_explicit_event_not_stale_report(self):
        from streamlit.testing.v1 import AppTest
        fix=Fixture();fix.state["scout_state"].update(discovery_watches=[{"url":RSS,"approved":True}],chart_countries=[],watches=[])
        rpc=shared.RPC("https://abcdefghijklmnopqrst.supabase.co","fixture-key",fix.transport)
        salt=b"0"*16;token=salt.hex()+":"+pbkdf2_hmac("sha256",b"fixture",salt,600000).hex()
        today=date.today()
        old=(today-timedelta(days=31)).isoformat()
        recent=(today-timedelta(days=12)).isoformat()
        values={RSS:rss(A,B),
                A:f'<main><p>Example App 1 downloads grew 40% on {old}.</p><a href="{store(1)}">Download</a></main>',
                B:f'<main><p>Example App 2 downloads grew by 20% on {recent}.</p><a href="{store(2)}">Download</a></main>',
                request_store(1):listing(1),request_store(2):listing(2)}
        def raw(self,h,path,max_bytes=3_000_000):
            if path=="/robots.txt":return ""
            if path=="/app-ads.txt":return "network.example.org, test, DIRECT"
            return values["https://"+h+path]
        def research(ident):
            return app_brief(dict(app="Example App 2",company="Publisher 2",bundle=ident,store=store(2)),8001)
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{"PUBLISHER_SIGNAL_DB":tmp+"/book.sqlite","SCOUT_AUTO_LIMIT":"2"}),patch("scout_shared.configuration",return_value=rpc),patch("scout_shared.dns_preflight",return_value=None),patch.object(core.Net,"raw",raw),patch("scout_auto.free_ready",return_value=True),patch("scout_auto.default_research",side_effect=research) as mock:
            at=AppTest.from_file("streamlit_app.py");at.secrets["PUBLISHER_SIGNAL_ACCESS"]=token
            at.run(timeout=30);at.sidebar.text_input[0].set_value("fixture");at.sidebar.button[0].click().run(timeout=30)
            at.button(key="scout_run_today").click().run(timeout=30)
            self.assertFalse(at.exception)
            self.assertEqual([x.args[0] for x in mock.call_args_list],[bundle(2)])
            self.assertEqual(len([x for x in at.text_area if x.label=="Email draft"]),1)
            self.assertTrue(any("reported app growth" in x.value for x in list(at.markdown)+list(at.caption)))
            at.run(timeout=30);self.assertFalse(at.exception);self.assertEqual(mock.call_count,1)

    def test_run_today_does_not_research_historical_or_sibling_claims(self):
        from streamlit.testing.v1 import AppTest
        fix=Fixture();fix.state["scout_state"].update(discovery_watches=[{"url":RSS,"approved":True}],chart_countries=[],watches=[])
        rpc=shared.RPC("https://abcdefghijklmnopqrst.supabase.co","fixture-key",fix.transport)
        salt=b"0"*16;token=salt.hex()+":"+pbkdf2_hmac("sha256",b"fixture",salt,600000).hex()
        stale=f'<main><p>Example App 1 downloads grew 40% last year.</p><p>Example App 1 Pro launched.</p><a href="{store(1)}">Download</a></main>'
        values={RSS:rss(A,B),A:stale,B:growth_article(2),request_store(1):listing(1),request_store(2):listing(2)}
        def raw(self,h,path,max_bytes=3_000_000):
            if path=="/robots.txt":return ""
            if path=="/app-ads.txt":return "network.example.org, test, DIRECT"
            return values["https://"+h+path]
        def research(ident):
            return app_brief(dict(app="Example App 2",company="Publisher 2",bundle=ident,store=store(2)),8001)
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{"PUBLISHER_SIGNAL_DB":tmp+"/book.sqlite","SCOUT_AUTO_LIMIT":"2"}),patch("scout_shared.configuration",return_value=rpc),patch("scout_shared.dns_preflight",return_value=None),patch.object(core.Net,"raw",raw),patch("scout_auto.free_ready",return_value=True),patch("scout_auto.default_research",side_effect=research) as mock:
            at=AppTest.from_file("streamlit_app.py");at.secrets["PUBLISHER_SIGNAL_ACCESS"]=token
            at.run(timeout=30);at.sidebar.text_input[0].set_value("fixture");at.sidebar.button[0].click().run(timeout=30)
            at.button(key="scout_run_today").click().run(timeout=30)
            self.assertFalse(at.exception)
            self.assertEqual([x.args[0] for x in mock.call_args_list],[bundle(2)])
            self.assertEqual(len([x for x in at.text_area if x.label=="Email draft"]),1)

    def test_discovery_preserves_source_and_ranks_strong_event(self):
        c=core.db(":memory:");self.addCleanup(c.close);f.init(c)
        watch={"url":RSS,"approved":True};net=Net({RSS:rss(A,B),A:generic_article(1),B:growth_article(2),request_store(1):listing(1),request_store(2):listing(2)})
        d.check(c,net,watch,time.time(),f,core)
        one,two=f.cards(c)
        self.assertEqual(one["discovery_event"],"")
        self.assertEqual(two["discovery_event"],"reported_numeric_growth")
        self.assertEqual(two["source"],B)
        self.assertIn("not verified DAU",two["reason"])
        self.assertGreater(priority.evaluate(two)["score"],priority.evaluate(one)["score"])
        self.assertEqual(tab.lead_view(two)["priority"],"Reported growth")
    def test_authenticated_run_prefers_growth_and_holds_unqualified(self):
        from streamlit.testing.v1 import AppTest
        fix=Fixture();fix.state["scout_state"].update(discovery_watches=[{"url":RSS,"approved":True}],chart_countries=[],watches=[])
        rpc=shared.RPC("https://abcdefghijklmnopqrst.supabase.co","fixture-key",fix.transport)
        salt=b"0"*16;token=salt.hex()+":"+pbkdf2_hmac("sha256",b"fixture",salt,600000).hex()
        values={RSS:rss(A,B),A:generic_article(1),B:growth_article(2),request_store(1):listing(1),request_store(2):listing(2)}
        def raw(self,h,path,max_bytes=3_000_000):
            if path=="/robots.txt":return ""
            if path=="/app-ads.txt":return "network.example.org, test, DIRECT"
            return values["https://"+h+path]
        def research(ident):
            i=2 if ident==bundle(2) else 1
            return app_brief(dict(app="Example App "+str(i),company="Publisher "+str(i),bundle=ident,store=store(i)),8001 if i==2 else 7000)
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{"PUBLISHER_SIGNAL_DB":tmp+"/book.sqlite","SCOUT_AUTO_LIMIT":"2"}),patch("scout_shared.configuration",return_value=rpc),patch("scout_shared.dns_preflight",return_value=None),patch.object(core.Net,"raw",raw),patch("scout_auto.free_ready",return_value=True),patch("scout_auto.default_research",side_effect=research) as mock:
            at=AppTest.from_file("streamlit_app.py");at.secrets["PUBLISHER_SIGNAL_ACCESS"]=token
            at.run(timeout=30);at.sidebar.text_input[0].set_value("fixture");at.sidebar.button[0].click().run(timeout=30)
            at.button(key="scout_run_today").click().run(timeout=30)
            self.assertFalse(at.exception)
            self.assertEqual([x.args[0] for x in mock.call_args_list],[bundle(2),bundle(1)])
            self.assertTrue(any("1 qualified, draft-ready" in x.value for x in at.caption))
            self.assertTrue(any(x.label=="Email draft" for x in at.text_area))
            self.assertTrue(any("reported app growth" in x.value for x in list(at.markdown)+list(at.caption)))
            self.assertEqual(len([x for x in at.text_area if x.label=="Email draft"]),1)
            at.run(timeout=30);self.assertFalse(at.exception);self.assertEqual(mock.call_count,2)

if __name__=="__main__":unittest.main()
