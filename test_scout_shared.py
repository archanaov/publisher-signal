import unittest,time,json,os
from unittest.mock import patch
import gtm_scout_core as core
import gtm_scout_feed as feed
import scout_shared as shared
import gtm_scout_tab as tab

class Fixture:
    def __init__(self):
        self.state={"scout_state":{"cards":[]}}
        self.version=1;self.token="token";self.gen=1;self.budget=[];self.claimed=False
        self.calls=[]
    def response(self):return dict(checkpoint=self.state,checkpoint_version=self.version,budget=self.budget,network_limits={})
    def transport(self,method,p):
        self.calls.append(method)
        if method=="scout_read":return self.response()
        if method=="scout_claim":
            if self.claimed:return {"status":"already_running"}
            self.claimed=True;return {**self.response(),"status":"claimed","token":self.token,"generation":self.gen}
        if method in ("scout_precharge","scout_save","scout_finish"):
            assert p["p_checkpoint_version"]==self.version
            patch=p["p_checkpoint"]["scout_state"]
            if patch:self.state["scout_state"].update(patch);self.version+=1
            if method=="scout_precharge":
                self.budget.append(time.time())
                return {"status":"charged","attempt_id":"attempt","checkpoint_version":self.version}
            if method=="scout_finish":
                self.claimed=False;return {"status":"finished","checkpoint_version":self.version}
        raise AssertionError(method)

class Tests(unittest.TestCase):
    def setUp(self):
        self.f=Fixture()
        self.rpc=shared.RPC("https://abcdefghijklmnopqrst.supabase.co","fixture-key",self.f.transport)
    def test_edit_persists_and_second_claim_blocked(self):
        c=shared.mirror(self.rpc.call("scout_read"))
        with shared.edit(self.rpc,c):
            self.assertRaisesRegex(shared.SharedUnavailable,"already running",shared.Session,self.rpc,"run")
            feed.put(c,"suppressed_publishers",["fixture studio"])
        c.close()
        new=shared.mirror(self.rpc.call("scout_read"))
        self.assertEqual(feed.get(new,"suppressed_publishers",[]),["fixture studio"])
        self.assertEqual(self.f.budget,[])
        new.close()
    def test_charge_before_network_and_no_fallback(self):
        sess=shared.Session(self.rpc,"run");c=shared.mirror(sess.claim)
        feed.put(c,"attempts",{"example":{"status":"in-flight"}});c.commit()
        n=shared.SharedNet(c,sess)
        def raw(self,h,p,max_bytes):
            assert self.session.rpc.transport.__self__.calls[-1]=="scout_precharge"
            raise ValueError("mocked network error")
        with patch.object(core.Net,"raw",raw):
            with self.assertRaises(ValueError):n.raw("example.org","/robots.txt")
        self.assertEqual(self.f.state["scout_state"]["attempts"]["example"]["status"],"in-flight")
        self.assertEqual(len(self.f.budget),1)
        sess.finish(c,"failed");c.close()
    def test_aborted_edit_not_persisted(self):
        c=shared.mirror(self.rpc.call("scout_read"))
        with self.assertRaises(ValueError):
            with shared.edit(self.rpc,c):
                feed.put(c,"suppressed_publishers",["fixture studio"]);c.commit()
                raise ValueError("abort")
        self.assertNotIn("suppressed_publishers",self.f.state["scout_state"])
        c.close()
    def test_stale_permit_never_dispatches(self):
        sess=shared.Session(self.rpc,"run");c=shared.mirror(sess.claim);n=shared.SharedNet(c,sess)
        with patch("scout_shared.time.monotonic",side_effect=[0,21]),patch.object(core.Net,"raw",side_effect=AssertionError("No dispatch")):
            with self.assertRaisesRegex(shared.SharedUnavailable,"expired"):n.raw("example.org","/robots.txt")
        self.assertEqual(len(self.f.budget),1);sess.finish(c,"failed");c.close()
    def test_no_secret_no_fallback(self):
        with patch.dict(os.environ,{"SCOUT_SHARED_REQUIRED":"1","SCOUT_SHARED_URL":"","SCOUT_SHARED_SECRET":""}):
            with self.assertRaises(shared.SharedUnavailable):shared.configuration()
    def test_checkpoint_no_ba(self):
        c=core.db(":memory:");feed.init(c)
        feed.put(c,"external_feed",{"data":"excluded"})
        feed.put(c,"completed_leads",{})
        self.assertEqual(shared.snapshot(c),{"completed_leads":{}})
    def test_entrypoint_shared_run(self):
        from streamlit.testing.v1 import AppTest
        from hashlib import pbkdf2_hmac
        salt=b"0"*16
        token=salt.hex()+":"+pbkdf2_hmac("sha256",b"fixture",salt,600000).hex()
        with patch("scout_shared.configuration",return_value=self.rpc),patch("scout_shared.run",return_value={"status":"completed","result":{}}) as run:
            at=AppTest.from_file("streamlit_app.py");at.secrets["PUBLISHER_SIGNAL_ACCESS"]=token
            # bookmarks SQLite path is temporary, no private source access.
            import tempfile
            with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{"PUBLISHER_SIGNAL_DB":tmp+"/book.sqlite"}):
                at.run(timeout=60);at.sidebar.text_input[0].set_value("fixture");at.sidebar.button[0].click().run(timeout=60)
                self.assertFalse(at.exception)
                self.assertEqual(at.button(key="scout_run_today").label,"Run now")
                at.button(key="scout_run_today").click().run(timeout=60)
                self.assertFalse(at.exception);run.assert_called_once()

    def test_hosted_empty_database_cannot_run(self):
        from streamlit.testing.v1 import AppTest
        from hashlib import pbkdf2_hmac
        import tempfile
        salt=b"0"*16
        token=salt.hex()+":"+pbkdf2_hmac("sha256",b"fixture",salt,600000).hex()
        at=AppTest.from_file("streamlit_app.py");at.secrets["PUBLISHER_SIGNAL_ACCESS"]=token
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{"PUBLISHER_SIGNAL_DB":tmp+"/book.sqlite","GTM_SCOUT_DB":tmp+"/scout.sqlite"}):
            at.run(timeout=60);at.sidebar.text_input[0].set_value("fixture");at.sidebar.button[0].click().run(timeout=60)
            self.assertFalse(at.exception)
            self.assertFalse(any(x.label=="Run today" for x in at.button))
            self.assertTrue(any("Hosted scans are disabled" in x.value for x in at.info))
