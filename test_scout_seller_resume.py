"""Seller scan runner fixtures: preserve pending lineage through one absence."""
import time
import unittest
import test_gtm_scout_feed as fixtures
from test_gtm_scout_feed import Net,doc,row,BASE,A,B,SYS,HOST
import gtm_scout_feed as f

class SellerResume(unittest.TestCase):
    def setUp(self):
        self.base=fixtures.ScoutFeed(methodName="test_seed_count_and_disabled")
        self.base.setUp()
        self.addCleanup(self.base.doCleanups)
        self.base.now=time.time()-40*f.DAY
        self.c=self.base.c
        self.feed_key="feed:"+f.feed_id(f.watches(self.c)[0])
        self.url="https://"+HOST+"/app-ads.txt"
        self.key=f.ident_key(SYS,"new")
        self.n=Net({A:doc(BASE),B:doc(BASE),self.url:SYS+", new, DIRECT"})
        self.base.runf(self.n)
    def scan(self,rows,day):
        self.n.data[A]=doc(rows)
        return self.base.runf(self.n,day)
    def test_one_absence_retains_original_join_date_without_checking_absent_account(self):
        self.scan(BASE+[row("new")],1)
        self.base.app()
        self.scan(BASE,2)
        self.assertNotIn(self.url,self.n.calls)
        snapshot=f.get(self.c,self.feed_key,{})
        self.assertEqual(snapshot["pending_joins"][self.key],HOST)
        self.assertEqual(snapshot["pending_join_dates"][self.key],f.stamp(self.base.now+f.DAY))
        self.scan(BASE+[row("new")],3)
        candidates=[x for x in f.cards(self.c) if f.actionable(x)]
        self.assertEqual(len(candidates),1)
        self.assertEqual(candidates[0]["observed"],f.stamp(self.base.now+f.DAY))
        self.assertEqual(candidates[0]["authorization_checked_at"],f.stamp(self.base.now+3*f.DAY))
        self.assertEqual(self.n.calls.count(self.url),1)
    def test_two_absences_discard_lineage_and_return_is_not_new(self):
        self.scan(BASE+[row("new")],1)
        self.scan(BASE,2)
        self.scan(BASE,3)
        self.assertNotIn(self.key,f.get(self.c,self.feed_key,{})["pending_joins"])
        self.base.app()
        self.scan(BASE+[row("new")],4)
        self.assertFalse(any(f.actionable(x) for x in f.cards(self.c)))
        self.assertIn("Previously seen declaration returned",[x["kind"] for x in f.cards(self.c)])
        self.assertNotIn(self.url,self.n.calls)
    def test_private_transition_discards_pending_lineage(self):
        self.scan(BASE+[row("new")],1)
        self.scan(BASE+[row("new",private=1)],2)
        self.assertNotIn(self.key,f.get(self.c,self.feed_key,{})["pending_joins"])
    def test_burst_preserves_registered_domain_and_reports_truncation(self):
        self.base.app()
        # Low lexical key would fall outside old newest/hash-sorted queue.
        ids=sorted((str(i) for i in range(1100)),key=lambda x:f.ident_key(SYS,"burst"+x))
        key=f.ident_key(SYS,"burst"+ids[0])
        rows=[row("burst"+ident,HOST if index==0 else "other"+ident+".example.org") for index,ident in enumerate(ids)]
        self.n.data[self.url]=OSError("Temporary fixture failure")
        self.scan(BASE+rows,1)
        snapshot=f.get(self.c,self.feed_key,{})
        self.assertEqual(len(snapshot["pending_joins"]),1000)
        self.assertEqual(snapshot["pending_joins"][key],HOST)
        details=f.get(self.c,"attempts",{})[self.feed_key.split(":")[1]]
        self.assertEqual(details["unretained_join_candidates"],100)
        self.assertEqual(details["unreported_declarations"],1000)
        self.n.data[self.url]=SYS+", burst"+ids[0]+", DIRECT"
        self.scan(BASE+rows,2)
        self.assertEqual(len([x for x in f.cards(self.c) if f.actionable(x)]),1)

if __name__=="__main__":unittest.main()
