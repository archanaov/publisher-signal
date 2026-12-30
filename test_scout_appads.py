import unittest,time,json
from unittest.mock import patch
import gtm_scout_core as core
import gtm_scout_feed as feed
import scout_appads as lane
import scout_shared as shared
from test_scout_shared import Fixture

class Net:
    def __init__(self,data):self.data=data;self.calls=[];self.run_count=0
    def get(self,url):
        self.calls.append(url);self.run_count+=2
        x=self.data[url]
        if isinstance(x,Exception):raise x
        return x
def registered(c,i=1,domain=None,company=None):
    host=domain or f"pub{i}.example.org";ident=f"com.test.app{i}"
    feed.add_app(c,{"app":f"App {i}","publisher":company or f"Publisher {i}",
         "source":f"https://play.google.com/store/apps/details?id={ident}",
         "website_links":[{"role":"website","url":"https://"+host+"/"}],"ads_disclosed":True},ident)
    return host,ident
class AppAds(unittest.TestCase):
    def setUp(self):
        self.c=core.db(":memory:");feed.init(self.c);self.addCleanup(self.c.close);self.t=time.time()
        self.h,self.ident=registered(self.c);self.src="https://"+self.h+"/app-ads.txt";self.c.commit()
        self.n=Net({self.src:"network.example.org, raw-account-001, DIRECT\n"})
    def test_baseline_new_delta_once_no_raw_identifiers(self):
        self.assertEqual(lane.check_due(self.c,self.n,self.t,feed,core)["checked"],[self.h])
        self.assertEqual(feed.cards(self.c),[])
        self.n.data[self.src]+="network2.example.org, secret-id-002, RESELLER\n"
        self.assertEqual(lane.check_due(self.c,self.n,self.t+60,feed,core)["checked"],[])
        self.assertEqual(self.n.calls.count(self.src),1)
        self.assertEqual(lane.check_due(self.c,self.n,self.t+lane.DAY,feed,core)["checked"],[self.h])
        cards=feed.cards(self.c);self.assertEqual(len(cards),1)
        self.assertEqual(cards[0]["kind"],"New direct app-ads authorization")
        self.assertEqual(cards[0]["bundle"],self.ident)
        self.assertTrue(feed.actionable(cards[0]))
        self.assertIn("unverified",cards[0]["scope"])
        persisted=json.dumps(feed.get(self.c,"aux_attempts",{}))+json.dumps(cards)
        self.assertNotIn("raw-account-001",persisted);self.assertNotIn("secret-id-002",persisted)
        lane.check_due(self.c,self.n,self.t+2*lane.DAY,feed,core);self.assertEqual(len(feed.cards(self.c)),1)
    def test_malformed_and_reappearance_no_false_delta(self):
        lane.read(self.c,self.n,self.h,self.t,feed,core)
        self.n.data[self.src]="<html>not a file</html>"
        with self.assertRaises(ValueError):lane.read(self.c,self.n,self.h,self.t+lane.DAY,feed,core)
        self.assertIsNone(lane.read(self.c,self.n,self.h,self.t+lane.DAY+1,feed,core))
        self.n.data[self.src]="network.example.org, raw-account-001, DIRECT\nnetwork2.example.org, new, DIRECT"
        lane.read(self.c,self.n,self.h,self.t+2*lane.DAY,feed,core)
        self.n.data[self.src]="network.example.org, raw-account-001, DIRECT"
        lane.read(self.c,self.n,self.h,self.t+3*lane.DAY,feed,core)
        self.n.data[self.src]+="\nnetwork2.example.org, new, RESELLER"
        lane.read(self.c,self.n,self.h,self.t+4*lane.DAY,feed,core)
        self.assertEqual(len(feed.cards(self.c)),1)
    def test_conflicting_tuple_and_relationship_change_not_new(self):
        lane.read(self.c,self.n,self.h,self.t,feed,core)
        self.n.data[self.src]="network.example.org, raw-account-001, DIRECT\nnetwork.example.org, raw-account-001, RESELLER"
        with self.assertRaises(ValueError):lane.read(self.c,self.n,self.h,self.t+lane.DAY,feed,core)
        self.n.data[self.src]="network.example.org, raw-account-001, RESELLER"
        lane.read(self.c,self.n,self.h,self.t+2*lane.DAY,feed,core)
        s=lane.state(self.c,feed)["domains"][self.h]
        self.assertEqual(s["relationship_changes"],1);self.assertEqual(feed.cards(self.c),[])
    def test_ambiguous_shared_domain_never_assigns_exact_app(self):
        registered(self.c,2,self.h,"Publisher 1")
        lane.read(self.c,self.n,self.h,self.t,feed,core)
        self.n.data[self.src]+="\nnetwork2.example.org, new, DIRECT"
        lane.read(self.c,self.n,self.h,self.t+lane.DAY,feed,core)
        x=feed.cards(self.c)[0];self.assertEqual(x["bundle"],"")
        self.assertIn("multiple apps",x["scope"])
        self.assertTrue(feed.actionable(x))
        registered(self.c,3,self.h,"Different Publisher")
        self.n.data[self.src]+="\nnetwork3.example.org, other, DIRECT"
        lane.read(self.c,self.n,self.h,self.t+2*lane.DAY,feed,core)
        self.assertEqual(len(feed.cards(self.c)),1)
    def test_budget_fair_rotation_and_no_guessed_domain(self):
        for i in range(2,7):
            h,_=registered(self.c,i);self.n.data["https://"+h+"/app-ads.txt"]="network.example.org, id, DIRECT"
        r=lane.check_due(self.c,self.n,self.t,feed,core)
        self.assertEqual(len(r["checked"]),4);self.assertEqual(len(r["deferred"]),2)
        q=lane.check_due(self.c,self.n,self.t+1,feed,core)
        self.assertEqual(len(q["checked"]),2)
        with self.assertRaisesRegex(ValueError,"Not an exact"):lane.read(self.c,self.n,"guessed.example.org",self.t,feed,core)
        self.assertNotIn("https://guessed.example.org/app-ads.txt",self.n.calls)
        self.c.executemany("insert into budget values(?)",[(time.time(),)]*core.GLOBAL_CAP);self.c.commit()
        n=Net(self.n.data);lane.check_due(self.c,n,self.t+lane.DAY,feed,core)
        self.assertEqual(n.calls,[])
    def test_seller_lane_reuses_same_day_snapshot(self):
        r=lane.read(self.c,self.n,self.h,self.t,feed,core)
        q=lane.read(self.c,self.n,self.h,self.t+1,feed,core)
        self.assertEqual(q,r);self.assertEqual(self.n.calls,[self.src])
    def test_shared_precharge_before_actual_network_mock(self):
        f=Fixture();f.state["scout_state"]["apps"]=feed.apps(self.c)
        rpc=shared.RPC("https://abcdefghijklmnopqrst.supabase.co","fixture-key",f.transport)
        s=shared.Session(rpc,"run");c=shared.mirror(s.claim);self.addCleanup(c.close)
        n=shared.SharedNet(c,s);n.approved_hosts.add(self.h)
        def raw(self,host,path,max_bytes=3_000_000):
            assert f.calls[-1]=="scout_precharge"
            return "" if path=="/robots.txt" else "network.example.org, id, DIRECT"
        with patch.object(core.Net,"raw",raw):
            lane.read(c,n,self.h,self.t,feed,core)
        self.assertEqual(len(f.budget),2)
        s.finish(c,"completed")
        self.assertIn(lane.STATE,f.state["scout_state"]["aux_attempts"])
