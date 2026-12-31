import unittest
from test_gtm_scout_feed import Net,doc,row,BASE,A,B,SYS,HOST
import test_gtm_scout_feed as fixture
import gtm_scout_feed as f

class Integrity(unittest.TestCase):
    def setUp(self):
        self.base=fixture.ScoutFeed(methodName="test_seed_count_and_disabled")
        self.base.setUp();self.addCleanup(self.base.doCleanups)
        self.c=self.base.c
    def scan(self,n,days=0):
        return self.base.runf(n,days)
    def add(self,ident,company):
        f.add_app(self.c,{"app":ident,"publisher":company,"source":"https://play.google.com/store/apps/details?id="+ident,"website_links":[{"role":"website","url":"https://"+HOST+"/"}]},ident)
        self.c.commit()
    def test_returning_not_new(self):
        n=Net({A:doc(BASE),B:doc(BASE)})
        self.scan(n)
        n.data[A]=doc(BASE[:-1]);self.scan(n,1);self.scan(n,2)
        n.data[A]=doc(BASE);self.scan(n,3)
        self.assertEqual([x["kind"] for x in f.cards(self.c)],["Declaration absent twice","Previously seen declaration returned"])
        self.assertFalse(any(f.actionable(x) for x in f.cards(self.c)))
    def test_changed_domain_after_single_missing_snapshot(self):
        n=Net({A:doc(BASE),B:doc(BASE)})
        self.scan(n)
        n.data[A]=doc(BASE[:-1]);self.scan(n,1)
        n.data[A]=doc(BASE[:-1]+[row("6","new-domain.example.org")]);self.scan(n,2)
        self.assertEqual([x["kind"] for x in f.cards(self.c)],["Seller domain changed"])
    def test_same_domain_multiple_apps_not_exact(self):
        self.add("demo.first","Example Publisher")
        self.add("demo.second","Example Publisher LLC")
        n=Net({A:doc(BASE),B:doc(BASE)})
        self.scan(n)
        n.data[A]=doc(BASE+[row("new")])
        n.data["https://"+HOST+"/app-ads.txt"]=SYS+", new, DIRECT\n"
        self.scan(n,1)
        verified=[x for x in f.cards(self.c) if f.actionable(x)]
        self.assertEqual(len(verified),1)
        self.assertEqual(verified[0]["kind"],"New publisher-domain authorization")
        self.assertEqual(verified[0]["bundle"],"")
    def test_conflicting_domain_owners_no_join(self):
        self.add("demo.first","First Owner")
        self.add("demo.second","Other Owner")
        n=Net({A:doc(BASE),B:doc(BASE)})
        self.scan(n)
        n.data[A]=doc(BASE+[row("new")])
        n.data["https://"+HOST+"/app-ads.txt"]=SYS+", new, DIRECT\n"
        self.scan(n,1)
        self.assertFalse(any(f.actionable(x) for x in f.cards(self.c)))
        self.assertNotIn("https://"+HOST+"/app-ads.txt",n.calls)
    def test_no_duplicate_direct_and_seller_signal(self):
        self.add("demo.first","Example Publisher")
        n=Net({A:doc(BASE),B:doc(BASE)})
        self.scan(n)
        source="https://"+HOST+"/app-ads.txt"
        x=f.make_card("New direct app-ads authorization",SYS,"Example Publisher",source,f.stamp(),bundle="demo.first",event=f.ident_key(SYS,"new"),relationship="DIRECT",programmatic_evidence=source,scope="Developer domain.")
        f.append_cards(self.c,[x]);self.c.commit()
        n.data[A]=doc(BASE+[row("new")]);n.data[source]=SYS+", new, DIRECT\n"
        self.scan(n,1)
        self.assertEqual([v["kind"] for v in f.cards(self.c) if f.actionable(v)],["New direct app-ads authorization"])
