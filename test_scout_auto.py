import unittest,time,os,tempfile
from unittest.mock import patch
from hashlib import pbkdf2_hmac
import gtm_scout_core as core
import gtm_scout_feed as feed
import gtm_scout_tab as tab
import scout_shared as shared
import scout_auto as auto
from test_scout_shared import Fixture
from test_scout_outreach import brief

def card(i,kind="New exact app-domain authorization",company=None):
    ident=f"com.fixture.app{i}"
    return feed.make_card(kind,"Publisher feed",company or f"Fixture Publisher {i}",f"https://fixture{i}.example/app-ads.txt",core.now(),
         app=f"Fixture App {i}",bundle=ident,store=f"https://play.google.com/store/apps/details?id={ident}",
         seller_source="https://seller.example/sellers.json",programmatic_evidence=f"https://fixture{i}.example/app-ads.txt",
         relationship="DIRECT",publication_date=core.now()[:10],event=str(i))
def app_brief(x,mau=8000):
    r=brief(mau);r["identity"].update(app=x["app"],publisher=x["company"],source=x["store"])
    r["appgoblin"]["source"]="https://appgoblin.info/apps/"+x["bundle"]
    # A store-linked authorization is domain-level, including exact-app cards.
    if x.get("source","").endswith("/app-ads.txt"):
        r["identity"]["website_links"]=[{"role":"website","url":x["source"].rsplit("/",1)[0]}]
    for k in ("opener","linkedin_opener"):r["recommendation"][k]=r["recommendation"][k].replace("Train Planner",x["app"])
    return r
class AutoTests(unittest.TestCase):
    def setUp(self):
        self.f=Fixture();self.rpc=shared.RPC("https://abcdefghijklmnopqrst.supabase.co","fixture-key",self.f.transport)
        self.cards=[card(1),card(2,"Observed chart rise"),card(3,"Verified app discovery")]
        self.f.state["scout_state"]["cards"]=self.cards
        self.c=shared.mirror(self.rpc.call("scout_read"));self.addCleanup(self.c.close)
        self.p=patch.dict(os.environ,{"SCOUT_AUTO_LIMIT":"2"});self.p.start();self.addCleanup(self.p.stop)
    def change(self):return shared.edit(self.rpc,self.c)
    def research(self,ident):
        rows=self.f.state["scout_state"]["aux_attempts"][auto.STATE]["records"]
        self.assertTrue(any(r["bundle"]==ident and r["status"]=="reserved" for r in rows.values()))
        return app_brief(next(x for x in self.cards if x["bundle"]==ident))
    def test_rank_limit_and_persisted_cross_session_dedup(self):
        with patch.object(core.Net,"raw",side_effect=AssertionError("No live scan")),patch.object(self,"research",wraps=self.research) as research:
            self.assertEqual(auto.execute(self.c,self.change,research=research,ready=lambda:True)["finished"],2)
            self.assertEqual([call.args[0] for call in research.call_args_list],[self.cards[0]["bundle"],self.cards[1]["bundle"]])
            self.assertEqual(auto.summary(self.c)["attempts"],2)
            self.assertEqual(auto.execute(self.c,self.change,research=research,ready=lambda:True)["finished"],0)
            fresh=shared.mirror(self.rpc.call("scout_read"));self.addCleanup(fresh.close)
            self.assertEqual(auto.execute(fresh,lambda:shared.edit(self.rpc,fresh),research=research,ready=lambda:True)["finished"],0)
            self.assertEqual(research.call_count,2)
        self.assertEqual(self.f.budget,[])
        rows=auto.summary(self.c)["records"]
        self.assertTrue(all(x["status"]=="ready" for x in rows.values()))
        self.assertTrue(all("recipient" not in x and "appgoblin" not in x for x in rows.values()))
        self.assertTrue(all("Hi Team" in x["body"] for x in rows.values()))
    def test_suppress_done_duplicate_and_unqualified(self):
        with self.change():
            tab.set_completed(self.c,self.cards[0],True)
            feed.put(self.c,"suppressed_publishers",[tab.publisher_key(self.cards[1]["company"])])
            feed.append_cards(self.c,[card(4,company=self.cards[0]["company"])])
        called=[]
        def research(ident):
            called.append(ident);return app_brief(self.cards[2],7000)
        self.assertEqual(auto.execute(self.c,self.change,research=research,ready=lambda:True)["finished"],1)
        self.assertEqual(called,[self.cards[2]["bundle"]])
        row=next(iter(auto.summary(self.c)["records"].values()))
        self.assertEqual(row["status"],"hold");self.assertNotIn("body",row)
    def test_quota_error_stops_and_no_retry(self):
        def blocked(ident):
            r=self.research(ident);r["search_blocked_status"]=429;return r
        with patch.object(self,"research",wraps=self.research) as research:
            self.assertEqual(auto.execute(self.c,self.change,research=blocked,ready=lambda:True)["finished"],1)
            self.assertTrue(auto.summary(self.c)["blocked"])
            self.assertEqual(auto.execute(self.c,self.change,research=research,ready=lambda:True)["finished"],0)
            self.assertEqual(research.call_count,1)
    def test_missing_free_approval_never_claims_or_calls(self):
        calls=len(self.f.calls)
        with patch.object(self,"research",side_effect=AssertionError("No provider")):
            auto.execute(self.c,self.change,research=self.research,ready=lambda:False)
        self.assertEqual(len(self.f.calls),calls);self.assertEqual(auto.summary(self.c)["attempts"],0)
    def test_concurrent_reservation_and_aborted_write(self):
        with self.assertRaises(ValueError):
            with self.change():
                auto.reserve(self.c)
                raise ValueError("abort")
        self.assertEqual(auto.summary(self.c)["attempts"],0)
        with self.change():reservation=auto.reserve(self.c)
        self.assertIsNotNone(reservation)
        with self.change():self.assertIsNone(auto.reserve(self.c))
        self.assertEqual(auto.summary(self.c)["attempts"],1)
        self.assertEqual(auto.execute(self.c,self.change,research=self.research,ready=lambda:True)["finished"],0)
    def test_preserve_other_attempts_and_cap_config(self):
        with self.change():feed.put(self.c,"aux_attempts",{"news:fixture":time.time()})
        with patch.dict(os.environ,{"SCOUT_AUTO_LIMIT":"999"}):
            self.assertEqual(auto.limit(),0)
            self.assertEqual(auto.execute(self.c,self.change,research=self.research,ready=lambda:True)["finished"],0)
        with patch.dict(os.environ,{"SCOUT_AUTO_LIMIT":"1"}):
            self.assertEqual(auto.execute(self.c,self.change,research=self.research,ready=lambda:True)["finished"],1)
        self.assertIn("news:fixture",feed.get(self.c,"aux_attempts",{}))
    def test_company_to_app_requires_one_recent_ad_evidence(self):
        pub="Example Publisher";x={"company":pub};pk=tab.publisher_key
        a={"company":pub,"store":"https://play.google.com/store/apps/details?id=com.demo.first","ad_evidence":"https://example.org/app-ads.txt","ad_evidence_at":core.now()[:10]}
        with patch.object(feed,"apps",return_value={"com.demo.first":a}):
            self.assertEqual(auto.candidate_bundle(self.c,x,pk),"com.demo.first")
        with patch.object(feed,"apps",return_value={"com.demo.first":a,"com.demo.second":dict(a,store="https://play.google.com/store/apps/details?id=com.demo.second")}):
            self.assertEqual(auto.candidate_bundle(self.c,x,pk),"")
        with patch.object(feed,"apps",return_value={"com.demo.first":dict(a,ad_evidence_at="2020-01-01")}):
            self.assertEqual(auto.candidate_bundle(self.c,x,pk),"")
    def test_current_publisher_mismatch_holds(self):
        r=app_brief(self.cards[0]);r["identity"]["publisher"]="Another entity"
        result=auto.outcome(r,self.cards[0]);self.assertEqual(result["status"],"hold");self.assertNotIn("body",result)
    def test_explicit_run_ui_and_rerenders_do_not_scan_again(self):
        from streamlit.testing.v1 import AppTest
        salt=b"0"*16;token=salt.hex()+":"+pbkdf2_hmac("sha256",b"fixture",salt,600000).hex()
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{"PUBLISHER_SIGNAL_DB":tmp+"/book.sqlite"}),patch("scout_shared.configuration",return_value=self.rpc),patch("scout_shared.run",return_value={"status":"completed","result":{}}) as run,patch("scout_auto.free_ready",return_value=True),patch("scout_auto.default_research",side_effect=self.research) as research:
            at=AppTest.from_file("streamlit_app.py");at.secrets["PUBLISHER_SIGNAL_ACCESS"]=token
            at.run(timeout=60);self.assertFalse(at.exception);self.assertEqual(research.call_count,0)
            at.sidebar.text_input[0].set_value("fixture");at.sidebar.button[0].click().run(timeout=60)
            self.assertFalse(at.exception);self.assertEqual(research.call_count,0)
            at.button(key="scout_run_today").click().run(timeout=60)
            self.assertFalse(at.exception);self.assertEqual(run.call_count,1);self.assertEqual(research.call_count,2)
            self.assertTrue(any(x.label=="Email draft" for x in at.text_area))
            self.assertTrue(any("2 qualified, draft-ready" in x.value for x in at.caption))
            at.run(timeout=60);self.assertEqual(research.call_count,2)
            at.button(key="scout_done_"+tab.lead_id(self.cards[0])).click().run(timeout=60)
            self.assertEqual(research.call_count,2);self.assertFalse(at.exception)
