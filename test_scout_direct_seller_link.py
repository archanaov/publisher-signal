"""A direct-lane card corroborated via seller feed retains cross-lane lineage."""
import unittest,time
import test_gtm_scout_feed as fixture
from test_gtm_scout_feed import Net,doc,row,BASE,A,B,SYS,HOST
import gtm_scout_feed as f
import gtm_scout_core as core
import gtm_scout_tab as tab
import scout_appads as lane

class DirectSellerLink(unittest.TestCase):
    def test_same_read_link_and_later_retirement(self):
        b=fixture.ScoutFeed(methodName="test_seed_count_and_disabled");b.setUp();self.addCleanup(b.doCleanups)
        b.now=time.time()-5*f.DAY;b.app();c=b.c
        src="https://"+HOST+"/app-ads.txt"
        n=Net({A:doc(BASE),B:doc(BASE),src:SYS+", other, DIRECT"})
        lane.read(c,n,HOST,b.now,f,core);b.runf(n)
        n.data[A]=doc(BASE[:-1]+[row("6")]);n.data[src]+="\n"+SYS+", 6, DIRECT"
        b.runf(n,1)
        matches=[x for x in f.cards(c) if f.actionable(x)]
        x,=matches
        self.assertEqual(x["kind"],"New direct app-ads authorization")
        self.assertEqual(x["seller_source"],A)
        self.assertEqual(x["seller_change_origin"],"changed")
        original=tab.lead_id(x)
        n.data[A]=ValueError("invalid feed");b.runf(n,2)
        self.assertTrue(f.actionable([z for z in f.cards(c) if tab.lead_id(z)==original][0]))
        n.data[A]=doc(BASE[:-1]+[row("6","new.example.org")]);b.runf(n,3)
        self.assertFalse(f.actionable([z for z in f.cards(c) if tab.lead_id(z)==original][0]))
        self.assertEqual(len([z for z in f.cards(c) if z["kind"] in f.AUTHORIZATION_KINDS]),1)
        # Actual authenticated offline UI consumes the same shared snapshot.
        import os,tempfile
        from unittest.mock import patch
        from hashlib import pbkdf2_hmac
        from streamlit.testing.v1 import AppTest
        from test_scout_shared import Fixture
        import scout_shared as shared
        fixture_state=Fixture();fixture_state.state["scout_state"].update(shared.snapshot(c))
        rpc=shared.RPC("https://abcdefghijklmnopqrst.supabase.co","fixture-key",fixture_state.transport)
        salt=b"0"*16;token=salt.hex()+":"+pbkdf2_hmac("sha256",b"fixture",salt,600000).hex()
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{"PUBLISHER_SIGNAL_DB":tmp+"/book.sqlite","SCOUT_AUTO_LIMIT":"2"}),patch("scout_shared.configuration",return_value=rpc),patch("scout_shared.run",return_value={"status":"completed","result":{}}),patch("scout_auto.free_ready",return_value=True),patch.object(core.Net,"raw",side_effect=AssertionError("No network")),patch("scout_auto.default_research",side_effect=AssertionError("Retired authorization")) as research:
            at=AppTest.from_file("streamlit_app.py");at.secrets["PUBLISHER_SIGNAL_ACCESS"]=token
            at.run(timeout=30);at.sidebar.text_input[0].set_value("fixture");at.sidebar.button[0].click().run(timeout=30)
            at.button(key="scout_run_today").click().run(timeout=30)
            self.assertFalse(at.exception);self.assertEqual(research.call_count,0)
            self.assertTrue(any("0 qualified, draft-ready" in x.value for x in at.caption))
        self.assertFalse(fixture_state.budget)
    def test_checkpoint_merge_keeps_direct_card_identity_and_retirement(self):
        c=core.db(":memory:");self.addCleanup(c.close);f.init(c)
        x=f.make_card("New direct app-ads authorization","network","Publisher","https://publisher.example.org/app-ads.txt",f.stamp(time.time()-3*f.DAY),event=f.ident_key(SYS,"6"),relationship="DIRECT",bundle="demo.app")
        f.append_cards(c,[x]);link=dict(x,seller_source=A,seller_change_origin="changed",authorization_checked_at=f.stamp(time.time()-2*f.DAY))
        f.append_cards(c,[link]);now=f.cards(c)[0]
        self.assertEqual(tab.lead_id(x),tab.lead_id(now));self.assertEqual(now["seller_source"],A)
        f.retire_authorizations(c,A,{},f.stamp(time.time()-f.DAY),seller=True)
        f.append_cards(c,[link])
        self.assertTrue(f.cards(c)[0].get("authorization_superseded_at"))
