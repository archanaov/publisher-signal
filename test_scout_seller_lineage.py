"""Offline seller-to-authorization lineage and trusted dashboard handoff."""
import unittest,time
from datetime import date
from test_gtm_scout_feed import Net,doc,row,BASE,A,B,SYS,HOST
import test_gtm_scout_feed as fixture
import gtm_scout_feed as f
import gtm_scout_core as core
import gtm_scout_tab as tab
from scout_priority import age

class Lineage(unittest.TestCase):
    def setUp(self):
        self.base=fixture.ScoutFeed(methodName="test_seed_count_and_disabled")
        self.base.setUp();self.addCleanup(self.base.doCleanups)
        self.c=self.base.c
        self.base.now=time.time()-40*f.DAY
        self.url="https://"+HOST+"/app-ads.txt"
        self.key=f.ident_key(SYS,"new")
        self.n=Net({A:doc(BASE),B:doc(BASE),self.url:SYS+", new, DIRECT"})
        self.base.runf(self.n)
    def discover(self,days=1):
        self.n.data[A]=doc(BASE+[row("new")])
        return self.base.runf(self.n,days)
    def test_temporary_failed_reads_do_not_exhaust_match_and_report_partial(self):
        self.base.app()
        self.n.data[self.url]=OSError("Temporary DNS failure")
        for days in range(1,5):
            result=self.discover(days)
            self.assertEqual(f.coverage(result)["status"],"partial")
            self.assertIn(self.url,result["aux"]["seller authorization checks"]["failed"])
            self.assertFalse(any(f.actionable(x) for x in f.cards(self.c)))
        self.n.data[self.url]=SYS+", new, DIRECT"
        result=self.discover(5)
        self.assertEqual(f.coverage(result)["status"],"verified")
        cards=[x for x in f.cards(self.c) if f.actionable(x)]
        self.assertEqual(len(cards),1)
        self.assertEqual(cards[0]["observed"],f.stamp(self.base.now+f.DAY))
        self.assertEqual(cards[0]["authorization_checked_at"],f.stamp(self.base.now+5*f.DAY))
        self.assertEqual(age(cards[0],date.fromisoformat(f.stamp(self.base.now+5*f.DAY)[:10])),4)
    def test_late_registration_keeps_real_observation_and_expires(self):
        self.discover()
        self.base.app();self.discover(5)
        card=[x for x in f.cards(self.c) if f.actionable(x)][0]
        original=f.stamp(self.base.now+f.DAY)
        self.assertEqual(card["observed"],original)
        self.assertTrue(f.fresh_signal(card,date.fromisoformat(f.stamp(self.base.now+31*f.DAY)[:10])))
        self.assertFalse(f.fresh_signal(card,date.fromisoformat(f.stamp(self.base.now+32*f.DAY)[:10])))
    def test_stale_pending_signal_does_not_get_reintroduced_as_new(self):
        self.discover()
        self.base.app()
        self.discover(32)
        self.assertFalse(any(f.actionable(x) for x in f.cards(self.c)))
        self.assertNotIn(self.url,self.n.calls)
    def test_three_successful_missing_reads_cap_matches(self):
        self.base.app()
        self.n.data[self.url]=SYS+", old, DIRECT"
        for days in range(1,4):self.discover(days)
        self.n.data[self.url]=SYS+", new, DIRECT"
        self.discover(4)
        self.assertEqual(self.n.calls.count(self.url),3)
        self.assertFalse(any(f.actionable(x) for x in f.cards(self.c)))
    def test_legacy_pending_recovers_original_card_date(self):
        self.discover()
        state_key="feed:"+f.feed_id(f.watches(self.c)[0]);snap=f.get(self.c,state_key,{})
        snap.pop("pending_join_dates");f.put(self.c,state_key,snap)
        self.base.app();self.discover(4)
        card=[x for x in f.cards(self.c) if f.actionable(x)][0]
        self.assertEqual(card["observed"],f.stamp(self.base.now+f.DAY))
    def test_legacy_without_card_fails_closed(self):
        self.discover()
        state_key="feed:"+f.feed_id(f.watches(self.c)[0]);snap=f.get(self.c,state_key,{})
        snap.pop("pending_join_dates");f.put(self.c,state_key,snap);f.put(self.c,"cards",[])
        self.base.app();self.discover(4)
        self.assertFalse(any(f.actionable(x) for x in f.cards(self.c)))
        self.assertNotIn(self.url,self.n.calls)
    def test_imported_retirement_does_not_revive_historical_opportunity(self):
        self.base.app();self.discover()
        now=time.time()
        before=f.daily_export(self.c,now-1)
        with tab.private_db(self.base.p.parent/"dashboard.sqlite") as dash:
            f.import_daily(dash,before,now)
            self.assertEqual(sum(f.actionable(x) for x in f.cards(dash)),1)
            self.n.data[A]=doc(BASE);self.base.runf(self.n,2)
            after=f.daily_export(self.c,now)
            f.import_daily(dash,after,now)
            self.assertFalse(any(f.actionable(x) for x in f.cards(dash)))
            # Older cards from another trusted merge cannot clear permanent
            # retirement for the same event.
            cards=f.cards(dash)
            f.append_cards(dash,[{k:v for k,v in card.items() if not k.startswith("authorization_superseded")} for card in cards])
            self.assertFalse(any(f.actionable(x) for x in f.cards(dash)))

class LineageUI(unittest.TestCase):
    def test_authenticated_lead_distinguishes_original_signal_and_check_date(self):
        import os,tempfile
        from unittest.mock import patch
        from hashlib import pbkdf2_hmac
        from streamlit.testing.v1 import AppTest
        from test_scout_shared import Fixture
        from test_scout_auto import card
        import scout_shared as shared
        fixture=Fixture()
        x=card(1);x["observed"]=f.stamp(time.time()-4*f.DAY)
        x["authorization_checked_at"]=f.stamp(time.time()-f.DAY)
        fixture.state["scout_state"]["cards"]=[x]
        rpc=shared.RPC("https://abcdefghijklmnopqrst.supabase.co","fixture-key",fixture.transport)
        salt=b"0"*16;token=salt.hex()+":"+pbkdf2_hmac("sha256",b"fixture",salt,600000).hex()
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{"PUBLISHER_SIGNAL_DB":tmp+"/book.sqlite"}),patch("scout_shared.configuration",return_value=rpc),patch("scout_auto.default_research",side_effect=AssertionError("No auto research")):
            at=AppTest.from_file("streamlit_app.py");at.secrets["PUBLISHER_SIGNAL_ACCESS"]=token
            at.run(timeout=30);at.sidebar.text_input[0].set_value("fixture");at.sidebar.button[0].click().run(timeout=30)
            self.assertFalse(at.exception)
            expected="Authorization checked "+x["authorization_checked_at"][:10]
            self.assertTrue(any(expected in a.value and x["observed"][:10] in a.value for a in at.caption))

if __name__=="__main__":unittest.main()
