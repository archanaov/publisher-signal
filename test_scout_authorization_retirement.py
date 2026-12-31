import unittest,time
import gtm_scout_feed as feed
import gtm_scout_core as core
import scout_appads as lane
from test_scout_appads import registered,Net
from scout_auto import matching
from gtm_scout_tab import publisher_key

class Retirement(unittest.TestCase):
    def setUp(self):
        self.c=core.db(":memory:");feed.init(self.c);self.addCleanup(self.c.close)
        self.host,self.ident=registered(self.c)
        self.src="https://"+self.host+"/app-ads.txt";self.t=time.time()-5*lane.DAY
        self.base="network.example.org, original, DIRECT\n"
        self.added="network2.example.org, newly-added, DIRECT\n"
        self.n=Net({self.src:self.base})
        lane.read(self.c,self.n,self.host,self.t,feed,core)
        self.n.data[self.src]+=self.added
        lane.read(self.c,self.n,self.host,self.t+lane.DAY,feed,core)
        self.assertTrue(feed.actionable(feed.cards(self.c)[0]))
    def test_failed_read_does_not_retire_then_missing_read_does(self):
        self.n.data[self.src]=ValueError("invalid")
        with self.assertRaises(ValueError):lane.read(self.c,self.n,self.host,self.t+2*lane.DAY,feed,core)
        self.assertTrue(feed.actionable(feed.cards(self.c)[0]))
        self.n.data[self.src]=self.base
        lane.read(self.c,self.n,self.host,self.t+3*lane.DAY,feed,core)
        self.assertFalse(feed.actionable(feed.cards(self.c)[0]))
        self.n.data[self.src]+=self.added
        lane.read(self.c,self.n,self.host,self.t+4*lane.DAY,feed,core)
        self.assertEqual(len(feed.cards(self.c)),1)
        self.assertFalse(feed.actionable(feed.cards(self.c)[0]))
    def test_changed_relationship_retires_old_without_new(self):
        self.n.data[self.src]=self.base+self.added.replace("DIRECT","RESELLER")
        lane.read(self.c,self.n,self.host,self.t+2*lane.DAY,feed,core)
        self.assertEqual(len(feed.cards(self.c)),1)
        self.assertFalse(feed.actionable(feed.cards(self.c)[0]))
    def test_newer_retirement_blocks_related_cached_draft(self):
        x=feed.cards(self.c)[0]
        related=feed.make_card("Verified app discovery","store",x["company"],x["store"],feed.stamp(self.t+lane.DAY),bundle=self.ident)
        row={"publisher":publisher_key(x["company"]),"bundle":self.ident,"at":self.t+lane.DAY+5,"status":"ready","body":"draft","mau":9000}
        self.n.data[self.src]=self.base
        lane.read(self.c,self.n,self.host,self.t+2*lane.DAY,feed,core)
        retired=feed.cards(self.c)[0]
        self.assertEqual(matching({"id":row},related,publisher_key,related_signals=[retired])["status"],"hold")
        self.assertEqual(matching({"id":row},related,publisher_key,related_signals=[dict(retired,bundle="com.other.app")]),row)
    def test_seller_read_retires_only_matching_seller_source(self):
        x=feed.cards(self.c)[0];x["kind"]="New exact app-domain authorization"
        x["seller_source"]="https://network2.example.org/sellers.json"
        feed.put(self.c,"cards",[x])
        feed.retire_authorizations(self.c,"https://other.example.org/sellers.json",{},feed.stamp(self.t+2*lane.DAY),seller=True)
        self.assertTrue(feed.actionable(feed.cards(self.c)[0]))
        feed.retire_authorizations(self.c,x["seller_source"],{x["event"]:"new-domain.example.org"},feed.stamp(self.t+2*lane.DAY),seller=True)
        self.assertFalse(feed.actionable(feed.cards(self.c)[0]))

class UI(unittest.TestCase):
    def test_retired_authorization_does_not_surface_old_draft(self):
        import os,tempfile
        from unittest.mock import patch
        from hashlib import pbkdf2_hmac
        from streamlit.testing.v1 import AppTest
        from test_scout_shared import Fixture
        from test_scout_auto import card,app_brief
        import scout_shared as shared
        from scout_auto import STATE,outcome
        from gtm_scout_tab import lead_id
        from datetime import datetime,timezone
        now=time.time();fixture=Fixture();x=card(1)
        x["observed"]=feed.stamp(now-60)
        p=outcome(app_brief(x),x);self.assertEqual(p["status"],"ready")
        p.update(publisher=publisher_key(x["company"]),bundle=x["bundle"],at=now-30)
        x.update(authorization_superseded_at=feed.stamp(now-5),authorization_superseded_reason="Comparable file changed.")
        newer=feed.make_card("Recent official commercial news","Official news",x["company"],"https://fixture.example/news",feed.stamp(now-45),publication_date=datetime.now(timezone.utc).date().isoformat(),programmatic_evidence="https://fixture.example/news",event="news",bundle=x["bundle"])
        fixture.state["scout_state"]["cards"]=[x,newer]
        fixture.state["scout_state"]["aux_attempts"]={STATE:{"version":1,"blocked_until":0,"records":{lead_id(x):p}}}
        rpc=shared.RPC("https://abcdefghijklmnopqrst.supabase.co","fixture-key",fixture.transport)
        salt=b"0"*16;token=salt.hex()+":"+pbkdf2_hmac("sha256",b"fixture",salt,600000).hex()
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{"PUBLISHER_SIGNAL_DB":tmp+"/book.sqlite"}),patch("scout_shared.configuration",return_value=rpc),patch("scout_auto.default_research",side_effect=AssertionError("No auto research")):
            at=AppTest.from_file("streamlit_app.py");at.secrets["PUBLISHER_SIGNAL_ACCESS"]=token
            at.run(timeout=30);at.sidebar.text_input[0].set_value("fixture");at.sidebar.button[0].click().run(timeout=30)
            self.assertFalse(at.exception)
            self.assertTrue(any("0 qualified, draft-ready" in a.value for a in at.caption))
            self.assertTrue(any("earlier supply authorization no longer matches" in a.value for a in at.markdown))
            self.assertFalse(any(a.label=="Email draft" for a in at.text_area))
