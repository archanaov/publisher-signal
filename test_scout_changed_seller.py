"""Changed seller domain is not new onboarding; require contemporaneous proof."""
import unittest,time
import test_gtm_scout_feed as fixture
from test_gtm_scout_feed import Net,doc,row,BASE,A,B,SYS,HOST
import gtm_scout_feed as f
import gtm_scout_core as core
import gtm_scout_tab as tab
import scout_appads as appads

class ChangedSeller(unittest.TestCase):
    def setUp(self):
        self.base=fixture.ScoutFeed(methodName="test_seed_count_and_disabled")
        self.base.setUp();self.addCleanup(self.base.doCleanups)
        self.base.now=time.time()-5*f.DAY
        self.c=self.base.c
        self.src="https://"+HOST+"/app-ads.txt"
        self.n=Net({A:doc(BASE),B:doc(BASE),self.src:SYS+", 6, DIRECT"})
        self.base.app()
        self.base.runf(self.n)
    def scan(self,day):
        self.n.data[A]=doc(BASE[:-1]+[row("6")])
        return self.base.runf(self.n,day)
    def ready(self):return [x for x in f.cards(self.c) if f.actionable(x)]
    def test_changed_domain_requires_exact_authorization_and_origin(self):
        self.n.data[self.src]=OSError("fixture DNS failure")
        self.scan(1)
        self.assertFalse(self.ready())
        self.n.data[self.src]=SYS+", 6, DIRECT"
        self.scan(2)
        card,=self.ready()
        self.assertEqual(card["seller_change_origin"],"changed")
        self.assertEqual(card["bundle"],"demo.app")
        self.assertEqual(card["observed"],f.stamp(self.base.now+f.DAY))
        self.assertEqual(card["authorization_checked_at"],f.stamp(self.base.now+2*f.DAY))
        self.assertIn("domain change",card["reason"])
        self.assertIn("Changed seller domain",str(tab.lead_view(card)))
        self.assertIn("Not proof of new onboarding",str(tab.lead_view(card)))
    def test_cached_earlier_authorization_not_fresh_or_attempt(self):
        # Independent app-ads lane performed a baseline before the seller change.
        appads.read(self.c,self.n,HOST,self.base.now+f.DAY/2,f,core)
        self.scan(1)
        self.assertFalse(self.ready())
        self.assertEqual(self.n.calls.count(self.src),1)
        state=f.get(self.c,"feed:"+f.feed_id(f.watches(self.c)[0]),{})
        self.assertEqual(state["join_attempts"],{})
        self.scan(2)
        card,=self.ready()
        self.assertEqual(card["observed"],f.stamp(self.base.now+f.DAY))
        self.assertEqual(self.n.calls.count(self.src),2)
    def test_changed_domain_shared_owners_not_actionable(self):
        f.add_app(self.c,{"app":"Other","publisher":"Other Publisher","source":"https://play.google.com/store/apps/details?id=other.app","website_links":[{"role":"website","url":"https://"+HOST}]}, "other.app")
        self.c.commit()
        self.scan(1)
        self.assertFalse(self.ready())
        self.assertNotIn(self.src,self.n.calls)
    def test_backup_preserves_origin(self):
        self.n.data[self.src]=SYS+", unrelated, DIRECT"
        self.scan(1)
        with tab.private_db(self.base.p.parent/"restored.sqlite") as dash:
            tab.restore(dash,tab.backup(self.c))
            key="feed:"+f.feed_id(f.watches(dash)[0])
            self.assertEqual(f.get(dash,key,{})["pending_join_origins"][f.ident_key(SYS,"6")],"changed")
if __name__=="__main__":unittest.main()
