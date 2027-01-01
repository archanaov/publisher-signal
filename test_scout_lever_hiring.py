"""Offline public Lever ATS path plus shared/private UI entry point."""
import json,time,tempfile,unittest,os
from unittest.mock import patch
from hashlib import pbkdf2_hmac
import gtm_scout_core as core
import gtm_scout_feed as f
import gtm_scout_tab as tab
import scout_shared as shared
from test_scout_hiring_checkpoint import StrictFixture,HOST,CAREERS,WATCH
from test_scout_auto import app_brief
from test_scout_appads import registered

def jid(i):return "00000000-0000-4000-8000-"+f"{i:012d}"
def lever(i,title="Ad Monetization Lead",region="global",token="acme"):
    return {"id":jid(i),"text":title,"hostedUrl":f"https://{f.LEVER_JOB_HOSTS[region]}/{token}/{jid(i)}",
            "descriptionPlain":"Synthetic description not persisted", "createdAt":9999999999999,
            "applyUrl":"https://never-read.example/apply"}
def api(skip=0,region="global",token="acme"):return f"https://{f.LEVER_API_HOSTS[region]}/v0/postings/{token}?mode=json&skip={skip}&limit=100"
def anchor(region="global",token="acme"):return f'<a href="https://{f.LEVER_JOB_HOSTS[region]}/{token}">Jobs</a>'
def response(*rows):return json.dumps(list(rows))
class Net:
    def __init__(self,values):self.values=values;self.calls=[];self.run_count=0
    def get(self,u,*args):
        self.calls.append(u);self.run_count+=1;v=self.values[u]
        if isinstance(v,Exception):raise v
        return v

class Lever(unittest.TestCase):
    def setUp(self):
        self.c=core.db(":memory:");f.init(self.c);self.addCleanup(self.c.close)
        self.t=time.time()-2*f.DAY
        self.n=Net({CAREERS:anchor(),api():response(lever(1),lever(2,"Programmatic Media Buyer"))})
    def test_undated_initial_baseline_and_new_later_delta(self):
        self.assertEqual(f.check_jobs(self.c,self.n,WATCH,self.t),"baseline")
        self.assertEqual(len(f.cards(self.c)),1)
        self.assertFalse(f.actionable(f.cards(self.c)[0]))
        self.assertEqual(f.cards(self.c)[0]["job_timing"],"undated baseline")
        self.n.values[api()]=response(lever(1),lever(3,"Ad Operations Manager"),lever(2,"Programmatic Media Buyer"))
        self.assertEqual(f.check_jobs(self.c,self.n,WATCH,self.t+f.DAY),"compared")
        leads=[x for x in f.cards(self.c) if f.actionable(x)]
        self.assertEqual([x["event"] for x in leads],[jid(3)])
        self.assertEqual(leads[0]["job_timing"],"newly observed")
        self.assertEqual(leads[0]["source_updated_at"],"")
        self.assertNotIn("publication_date",leads[0])
        self.assertEqual(leads[0]["person"],"")
        self.assertNotIn("descriptionPlain",json.dumps(shared.snapshot(self.c)))
        self.assertNotIn("createdAt",json.dumps(shared.snapshot(self.c)))
        for k,v in shared.snapshot(self.c).items():tab.validate_state(k,v)
        f.check_jobs(self.c,self.n,WATCH,self.t+2*f.DAY)
        self.assertEqual(len(f.cards(self.c)),2)
    def test_eu_exact_board_anchor_only(self):
        self.n=Net({CAREERS:anchor("eu"),api(region="eu"):response(lever(1,region="eu"))})
        f.check_jobs(self.c,self.n,WATCH,self.t)
        self.assertEqual(self.n.calls,[CAREERS,api(region="eu")])
        self.assertEqual(f.get(self.c,"jobs:acme",{})["region"],"eu")
    def test_unlinked_or_ambiguous_board_never_queries_api(self):
        for text in (anchor(token="another"),anchor()+anchor("eu"),"<!--"+anchor()+"-->"):
            c=core.db(":memory:");f.init(c)
            n=Net({CAREERS:text})
            with self.assertRaisesRegex(ValueError,"corroborate"):f.check_jobs(c,n,WATCH,self.t)
            self.assertEqual(n.calls,[CAREERS]);self.assertIsNone(f.get(c,"jobs:acme",None));c.close()
    def test_paginated_complete_read_vs_failed_page_preserves_prior(self):
        f.check_jobs(self.c,self.n,WATCH,self.t)
        prior=f.get(self.c,"jobs:acme",{})
        self.n.values[api()]=response(*(lever(i,"Product Manager") for i in range(100,200)))
        self.n.values[api(100)]=OSError("Temporary outage")
        with self.assertRaises(OSError):f.check_jobs(self.c,self.n,WATCH,self.t+f.DAY)
        self.assertEqual(f.get(self.c,"jobs:acme",{}),prior)
        self.n.values[api(100)]=response(lever(1),lever(201,"Ad Revenue Manager"))
        self.assertEqual(f.check_jobs(self.c,self.n,WATCH,self.t+2*f.DAY),"compared")
        self.assertEqual([x["event"] for x in f.cards(self.c) if f.actionable(x)],[jid(201)])
    def test_duplicate_page_and_oversized_board_fail_closed(self):
        rows=lambda start:response(*(lever(i,"Product Manager") for i in range(start,start+100)))
        self.n.values[api()]=rows(100);self.n.values[api(100)]=rows(100)
        with self.assertRaisesRegex(ValueError,"Duplicate paginated"):f.check_jobs(self.c,self.n,WATCH,self.t)
        self.assertIsNone(f.get(self.c,"jobs:acme",None))
        self.n.values[api(100)]=rows(200);self.n.values[api(200)]=rows(300)
        with self.assertRaisesRegex(ValueError,"three complete pages"):f.check_jobs(self.c,self.n,WATCH,self.t+f.DAY)
        self.assertNotIn(api(300),self.n.calls)
    def test_cross_board_hosted_url_never_comparable(self):
        x=lever(3);x["hostedUrl"]=lever(3,region="eu")["hostedUrl"]
        self.n.values[api()]=response(x)
        with self.assertRaisesRegex(ValueError,"scope mismatch"):f.check_jobs(self.c,self.n,WATCH,self.t)
        self.assertIsNone(f.get(self.c,"jobs:acme",None))
    def test_hiring_budget_defer_and_oldest_due_rotation(self):
        f.put(self.c,"watches",[]);f.put(self.c,"chart_countries",[])
        f.put(self.c,"job_watches",[dict(WATCH,token="recent"),dict(WATCH,token="older")])
        f.put(self.c,"aux_attempts",{"jobs:recent":self.t-2*f.DAY,"jobs:older":self.t-3*f.DAY});self.c.commit()
        n=Net({});n.run_count=core.RUN_CAP-6
        calls=[]
        def check(c,net,b,clock):
            calls.append(b["token"]);net.run_count+=6
            return "baseline"
        with patch.object(f,"check_jobs",side_effect=check):
            r=f.daily(self.c,clock=self.t,net=n)
            self.assertEqual(calls,["older"]);self.assertEqual(len(r["aux"]["hiring rotation"]["deferred"]),1)
            self.assertEqual(f.get(self.c,"aux_attempts",{})["jobs:recent"],self.t-2*f.DAY)
            n.run_count=core.RUN_CAP;calls.clear()
            r=f.daily(self.c,clock=self.t,net=n)
            self.assertEqual(calls,[]);self.assertEqual(len(r["aux"]["hiring rotation"]["deferred"]),2)

class EntryPoint(unittest.TestCase):
    def test_authenticated_lever_delta_creates_qualified_draft(self):
        from streamlit.testing.v1 import AppTest
        fixture=StrictFixture()
        c=core.db(":memory:");f.init(c)
        _,ident=registered(c,1,HOST,WATCH["company"])
        n=Net({CAREERS:anchor(),api():response(lever(1))})
        f.check_jobs(c,n,WATCH,time.time()-2*f.DAY)
        fixture.state["scout_state"].update(shared.snapshot(c),job_watches=[WATCH],chart_countries=[],watches=[])
        c.close()
        rpc=shared.RPC("https://abcdefghijklmnopqrst.supabase.co","fixture-key",fixture.transport)
        salt=b"0"*16;token=salt.hex()+":"+pbkdf2_hmac("sha256",b"fixture",salt,600000).hex()
        source=f"https://play.google.com/store/apps/details?id={ident}"
        def raw(self,h,path,max_bytes=3_000_000):
            if path=="/robots.txt":return ""
            if h==HOST and path=="/careers":return anchor()
            if h==HOST and path=="/app-ads.txt":return "network.example.org, test, DIRECT"
            if h=="api.lever.co" and path=="/v0/postings/acme?mode=json&skip=0&limit=100":
                assert h in self.approved_hosts
                return response(lever(1),lever(3,"Ad Operations Manager"),lever(4,"Programmatic Media Buyer"))
            raise AssertionError("unexpected source")
        def research(bundle):
            self.assertEqual(bundle,ident)
            return app_brief({"app":"App 1","company":WATCH["company"],"store":source,"bundle":ident})
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{"PUBLISHER_SIGNAL_DB":tmp+"/book.sqlite","SCOUT_AUTO_LIMIT":"2"}),patch("scout_shared.configuration",return_value=rpc),patch("scout_shared.dns_preflight",return_value=None),patch.object(core.Net,"raw",raw),patch("scout_auto.free_ready",return_value=True),patch("scout_auto.default_research",side_effect=research) as mock:
            at=AppTest.from_file("streamlit_app.py");at.secrets["PUBLISHER_SIGNAL_ACCESS"]=token
            at.run(timeout=30);at.sidebar.text_input[0].set_value("fixture");at.sidebar.button[0].click().run(timeout=30)
            self.assertEqual(mock.call_count,0)
            at.button(key="scout_run_today").click().run(timeout=30)
            self.assertFalse(at.exception)
            self.assertEqual(mock.call_count,1)
            self.assertTrue(any("1 qualified, draft-ready" in a.value for a in at.caption))
            self.assertTrue(any("publication date unknown" in a.value for a in at.markdown))
            self.assertTrue(any(x.label=="Email draft" for x in at.text_area))
            self.assertTrue(all("Programmatic Media Buyer" not in a.value for a in at.markdown))
        persisted=fixture.state["scout_state"]
        self.assertEqual(persisted["jobs:acme"]["provider"],"lever")
        self.assertEqual(len([x for x in persisted["cards"] if f.actionable(x)]),1)
        mirror=shared.mirror(rpc.call("scout_read"));mirror.close()

if __name__=="__main__":unittest.main()
