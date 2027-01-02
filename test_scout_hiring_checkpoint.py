"""Offline owner-bound hiring source, actual shared run and UI."""
import json,time,tempfile,unittest,os,re
from datetime import date,timedelta
from unittest.mock import patch
from hashlib import pbkdf2_hmac
import gtm_scout_core as core
import gtm_scout_feed as f
import gtm_scout_tab as tab
import scout_shared as shared
from test_scout_shared import Fixture
from test_scout_auto import app_brief
from test_scout_appads import registered
from scout_outreach import draft_plan,audience

HOST="publisher.example.org"
CAREERS="https://"+HOST+"/careers"
BOARD="https://boards-api.greenhouse.io/v1/boards/acme/jobs"
LINK='<a href="https://boards.greenhouse.io/acme">Open roles</a>'
WATCH={"company":"Publisher 1","company_url":CAREERS,"token":"acme","approved":True}
def job(i,title,updated=None):
    return {"id":i,"title":title,"absolute_url":f"https://job-boards.greenhouse.io/acme/jobs/{i}","updated_at":updated or core.now()}
def data(*jobs):return json.dumps({"jobs":jobs,"meta":{"total":len(jobs)}})
class Net:
    def __init__(self,values):self.values=values;self.calls=[]
    def get(self,u,*args):self.calls.append(u);v=self.values[u];return v

class StrictFixture(Fixture):
    """Simulate the real SQL top-level checkpoint allowlist; previous
    jobs:acme:missing never satisfied this schema."""
    def transport(self,method,p):
        if method in {"scout_precharge","scout_save","scout_finish"}:
            for k,v in p["p_checkpoint"]["scout_state"].items():
                if k in {"apps","attempts","aux_attempts","last_run","completed_leads","watches","cards","job_watches","chart_countries"}:continue
                if re.fullmatch(r"jobs:[A-Za-z0-9_-]{1,75}",k):continue
                raise AssertionError("Unsupported shared checkpoint key: "+k)
        return super().transport(method,p)

class Hiring(unittest.TestCase):
    def setUp(self):
        self.c=core.db(":memory:");f.init(self.c);self.addCleanup(self.c.close)
        self.t=time.time()-2*f.DAY
        self.n=Net({CAREERS:LINK,BOARD:data(job(1,"Ad Monetization Lead"),job(2,"Senior Programmatic Media Buyer"),job(3,"AdTech Recruiter"),job(4,"Ad Operations Manager","2020-01-01"))})
    def test_only_current_sell_side_opening_and_checkpoint_schema(self):
        self.assertEqual(f.check_jobs(self.c,self.n,WATCH,self.t),"baseline")
        self.assertEqual([x["role"] for x in f.cards(self.c)],["Ad Monetization Lead"])
        x=f.cards(self.c)[0]
        self.assertEqual(x["person"],"")
        self.assertTrue(x["source_updated_at"]);self.assertNotIn("publication_date",x)
        self.assertFalse(f.actionable(dict(x,role="Senior Programmatic Media Buyer")))
        self.assertNotIn("jobs:acme:missing",shared.snapshot(self.c))
        for k,v in shared.snapshot(self.c).items():tab.validate_state(k,v)
        self.n.values[BOARD]=data(job(5,"Ad Operations Manager","2020-01-01"))
        f.check_jobs(self.c,self.n,WATCH,self.t+f.DAY)
        self.assertTrue(f.actionable(f.cards(self.c)[0]))
        self.assertEqual(f.get(self.c,"jobs:acme",{})["missing"],{"1":1})
        f.check_jobs(self.c,self.n,WATCH,self.t+2*f.DAY)
        self.assertFalse(f.actionable(f.cards(self.c)[0]))
        self.assertEqual(f.get(self.c,"jobs:acme",{})["missing"],{"1":2})
        self.assertEqual(len(f.cards(self.c)),1)
    def test_invalid_link_is_not_board_corroboration(self):
        self.n.values[CAREERS]='<!-- '+LINK+' --><script>'+LINK+'</script>'
        with self.assertRaisesRegex(ValueError,"corroborate"):f.check_jobs(self.c,self.n,WATCH,self.t)
        self.assertNotIn(BOARD,self.n.calls)
    def test_malformed_relevant_job_url_preserves_baseline(self):
        f.check_jobs(self.c,self.n,WATCH,self.t)
        before=f.get(self.c,"jobs:acme",{})
        bad=job(1,"Ad Monetization Lead");bad["absolute_url"]="https://other.example/jobs/1"
        self.n.values[BOARD]=data(bad)
        with self.assertRaisesRegex(ValueError,"exact public board"):f.check_jobs(self.c,self.n,WATCH,self.t+f.DAY)
        self.assertEqual(f.get(self.c,"jobs:acme",{}),before)
        self.assertTrue(f.actionable(f.cards(self.c)[0]))
    def test_old_packet_does_not_revive_closed_job(self):
        f.check_jobs(self.c,self.n,WATCH,self.t)
        oldest=f.cards(self.c)[0];self.n.values[BOARD]=data()
        f.check_jobs(self.c,self.n,WATCH,self.t+f.DAY)
        f.check_jobs(self.c,self.n,WATCH,self.t+2*f.DAY)
        f.append_cards(self.c,[oldest])
        self.assertFalse(f.actionable(f.cards(self.c)[0]))
    def test_legacy_local_counter_rebased_and_checkpoint_valid(self):
        f.put(self.c,"jobs:acme",{"1":{"title":"Ad Monetization Lead","source":job(1,"Ad Monetization Lead")["absolute_url"],"updated":core.now()[:10]}})
        f.put(self.c,"jobs:acme:missing",{"1":1});self.c.commit()
        with tempfile.TemporaryDirectory() as tmp:
            blob=tab.backup(self.c)
            with tab.private_db(tmp+"/restored.sqlite") as restored:
                tab.restore(restored,blob)
                self.assertIsNone(f.get(restored,"jobs:acme:missing",None))
                self.assertEqual(f.check_jobs(restored,self.n,WATCH,self.t),"baseline")
                self.assertEqual(f.get(restored,"jobs:acme",{})["version"],2)
    def test_named_generic_subscription_not_an_ad_appointment(self):
        title="Publisher 1 appoints Jane Smith"
        self.assertIsNone(f.appointment("Publisher 1 appointed Jane Smith as Head of Monetization. Another unit grew ad revenue.",title,"Publisher 1"))
        self.assertEqual(f.appointment("Publisher 1 appointed Jane Smith as Head of Monetization. Jane will oversee ad monetization.",title,"Publisher 1"),("Jane Smith","Head of Monetization"))
    def test_detached_start_and_uncertain_future_hold(self):
        today=date.fromisoformat(core.now()[:10])
        day=(today+timedelta(days=10)).isoformat()
        text="Publisher 1 announced the appointment of Jane Smith as Head of Ad Monetization. The appointment takes effect on "+day+"."
        self.assertEqual(f.appointment_start_precision(text,"Jane Smith",today.isoformat()),day)
        rss="https://"+HOST+"/rss";article="https://"+HOST+"/announcement"
        feed=f'<rss><channel><item><title>Publisher 1 appoints Jane Smith</title><link>{article}</link><pubDate>{today.isoformat()}</pubDate></item></channel></rss>'
        article_body="<article>Publisher 1 announced the appointment of Jane Smith as Head of Ad Monetization. She will join in the coming weeks.</article>"
        n=Net({rss:feed,article:article_body})
        f.check_news(self.c,n,{"company":"Publisher 1","url":rss,"approved":True},self.t)
        x=f.cards(self.c)[0];self.assertEqual(x["effective_uncertain"],"yes")
        self.assertTrue(f.appointment_pending(x))
        x.update(bundle="com.test.app1",app="App 1",store="https://play.google.com/store/apps/details?id=com.test.app1")
        r=app_brief(x)
        self.assertTrue(audience(r,x)["qualified"])
        self.assertFalse(draft_plan(r,x,audience(r,x))["draft_ready"])
        self.assertIn("Start date not established",tab.lead_view(x)["signal"])

class EntryPoint(unittest.TestCase):
    def test_actual_authenticated_run_persists_hiring_and_qualifies_exact_app(self):
        from streamlit.testing.v1 import AppTest
        fixture=StrictFixture()
        with core.db(":memory:") as c:
            f.init(c)
            _,ident=registered(c,1,HOST,WATCH["company"])
            fixture.state["scout_state"].update(apps=f.apps(c),job_watches=[WATCH],chart_countries=[],watches=[])
        rpc=shared.RPC("https://abcdefghijklmnopqrst.supabase.co","fixture-key",fixture.transport)
        salt=b"0"*16;token=salt.hex()+":"+pbkdf2_hmac("sha256",b"fixture",salt,600000).hex()
        source=f"https://play.google.com/store/apps/details?id={ident}"
        def raw(self,h,path,max_bytes=3_000_000):
            if path=="/robots.txt":return ""
            if h==HOST and path=="/careers":return LINK
            if h==HOST and path=="/app-ads.txt":return "network.example.org, test, DIRECT"
            if h=="boards-api.greenhouse.io":return data(job(1,"Ad Monetization Lead"),job(2,"Programmatic Media Buyer"))
            raise AssertionError("unexpected source")
        def research(bundle):
            self.assertEqual(bundle,ident)
            return app_brief({"app":"App 1","company":WATCH["company"],"store":source,"bundle":ident})
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{"PUBLISHER_SIGNAL_DB":tmp+"/book.sqlite","SCOUT_AUTO_LIMIT":"2"}),patch("scout_shared.configuration",return_value=rpc),patch("scout_shared.dns_preflight",return_value=None),patch.object(core.Net,"raw",raw),patch("scout_auto.free_ready",return_value=True),patch("scout_auto.default_research",side_effect=research) as mock:
            at=AppTest.from_file("streamlit_app.py");at.secrets["PUBLISHER_SIGNAL_ACCESS"]=token
            at.run(timeout=30);at.sidebar.text_input[0].set_value("fixture");at.sidebar.button[0].click().run(timeout=30)
            at.button(key="scout_run_today").click().run(timeout=30)
            self.assertFalse(at.exception)
            self.assertEqual(mock.call_count,1)
            self.assertTrue(any("1 qualified, draft-ready" in a.value for a in at.caption))
            self.assertTrue(any("no hire identified" in a.value for a in at.markdown))
            self.assertTrue(any(x.label=="Email draft" for x in at.text_area))
            self.assertTrue(all("Programmatic Media Buyer" not in a.value for a in at.markdown))
        persisted=fixture.state["scout_state"]
        self.assertEqual(persisted["jobs:acme"]["version"],2)
        self.assertNotIn("jobs:acme:missing",persisted)
        c=shared.mirror(rpc.call("scout_read"));c.close()

if __name__=="__main__":unittest.main()
