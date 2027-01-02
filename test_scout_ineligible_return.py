"""Do not convert public -> ineligible -> public into a new onboarding."""
import json,time,unittest,tempfile,os
from unittest.mock import patch
from hashlib import pbkdf2_hmac
from streamlit.testing.v1 import AppTest
from test_gtm_scout_feed import Net,doc,row,BASE,A,B,SYS,HOST
import test_gtm_scout_feed as fixtures
import gtm_scout_feed as f
import gtm_scout_core as core
import gtm_scout_tab as tab
import scout_shared as shared
from test_scout_shared import Fixture

class IneligibleReturn(unittest.TestCase):
    def setUp(self):
        self.base=fixtures.ScoutFeed(methodName="test_seed_count_and_disabled")
        self.base.setUp();self.addCleanup(self.base.doCleanups)
        self.c=self.base.c;self.base.now=time.time()-5*f.DAY
        self.base.app()
        self.feed_key="feed:"+f.feed_id(f.watches(self.c)[0])
        self.src="https://"+HOST+"/app-ads.txt"
        self.n=Net({A:doc(BASE),B:doc(BASE),self.src:SYS+", 6, DIRECT"})
        self.base.runf(self.n)
    def scan(self,rows,day):
        self.n.data[A]=doc(rows)
        return self.base.runf(self.n,day)
    def test_confidential_hash_only_then_restore_return(self):
        key=f.ident_key(SYS,"6")
        self.scan(BASE[:-1]+[row("6","secret.example.org",private=1),row("private-only","never-store.example.org",private=1)],1)
        snapshot=f.get(self.c,self.feed_key,{})
        self.assertEqual(snapshot["ineligible_history"],[key])
        self.assertNotIn("secret.example.org",json.dumps(snapshot))
        self.assertNotIn(f.ident_key(SYS,"private-only"),json.dumps(snapshot))
        self.assertNotIn(key,snapshot["rows"])
        # Invalid read cannot clear opaque prior-public history.
        self.n.data[A]=ValueError("fixture invalid read")
        self.base.runf(self.n,2)
        self.assertEqual(f.get(self.c,self.feed_key,{}),snapshot)
        with tab.private_db(self.base.p.parent/"restored.sqlite") as dash:
            tab.restore(dash,tab.backup(self.c))
            self.assertEqual(f.get(dash,self.feed_key,{})["ineligible_history"],[key])
        self.scan(BASE,3)
        self.assertEqual([x["kind"] for x in f.cards(self.c)],["Previously seen declaration returned"])
        self.assertNotIn(self.src,self.n.calls)
        self.assertFalse(any(f.actionable(x) for x in f.cards(self.c)))
    def test_ineligible_domain_change_is_return_not_new(self):
        for day,record in [(1,row("6",kind="BOTH")),(2,row("6","invalidhostname"))]:
            self.scan(BASE[:-1]+[record],day)
        self.scan(BASE[:-1]+[row("6","different.example.org")],3)
        self.assertEqual([x["kind"] for x in f.cards(self.c)],["Previously seen declaration returned"])
        self.assertNotIn(self.src,self.n.calls)
    def test_authenticated_run_today_suppresses_returned_declaration(self):
        self.scan(BASE[:-1]+[row("6",private=1)],1)
        self.scan(BASE,2)
        fixture=Fixture();fixture.state["scout_state"].update(shared.snapshot(self.c))
        rpc=shared.RPC("https://abcdefghijklmnopqrst.supabase.co","fixture-key",fixture.transport)
        salt=b"0"*16;token=salt.hex()+":"+pbkdf2_hmac("sha256",b"fixture",salt,600000).hex()
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{"PUBLISHER_SIGNAL_DB":tmp+"/book.sqlite","SCOUT_AUTO_LIMIT":"2"}),patch("scout_shared.configuration",return_value=rpc),patch("scout_shared.run",return_value={"status":"completed","result":{}}),patch("scout_auto.free_ready",return_value=True),patch.object(core.Net,"raw",side_effect=AssertionError("No network")),patch("scout_auto.default_research",side_effect=AssertionError("No new authorization")) as research:
            at=AppTest.from_file("streamlit_app.py");at.secrets["PUBLISHER_SIGNAL_ACCESS"]=token
            at.run(timeout=30);at.sidebar.text_input[0].set_value("fixture");at.sidebar.button[0].click().run(timeout=30)
            at.button(key="scout_run_today").click().run(timeout=30)
            self.assertFalse(at.exception)
            self.assertEqual(research.call_count,0)
            self.assertTrue(any("0 qualified, draft-ready" in x.value for x in at.caption))
        self.assertFalse(fixture.budget)
