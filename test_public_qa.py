import os
import tempfile
import time
import unittest
from hashlib import pbkdf2_hmac
from pathlib import Path
from unittest.mock import patch
from qa_budget import PublicBudget


class PublicQAGuardrails(unittest.TestCase):
    def test_process_cap_cooldown_and_concurrency(self):
        clock=[100]
        gate=PublicBudget(cap=2,period=100,gap=15,clock=lambda:clock[0])
        with gate.research():
            with self.assertRaisesRegex(ValueError,"Another"):
                with gate.research(): pass
        with self.assertRaisesRegex(ValueError,"wait briefly"):
            with gate.research(): pass
        clock[0]+=15
        with self.assertRaises(RuntimeError):
            with gate.research(): raise RuntimeError("bounded provider error")
        clock[0]+=15
        with self.assertRaisesRegex(ValueError,"allowance reached"):
            with gate.research(): pass
        clock[0]+=100
        with gate.research(): pass

    def test_actual_engine_disables_appgoblin_even_if_secret_configured(self):
        from signal_engine import Desk
        class Empty:
            def search(self,objective,queries):
                return {"results":[]}
        with patch.dict(os.environ,{"APPGOBLIN_API_KEY":"synthetic-placeholder","APPGOBLIN_FREE_APPROVED":"1"}),patch("signal_engine.signals",side_effect=AssertionError("Configured AppGoblin must not run")) as blocked:
            result=Desk(Empty).research("example.app",appgoblin_enabled=False)
        blocked.assert_not_called()
        self.assertEqual(result["appgoblin"]["status"],"disabled")
        self.assertEqual(result["appgoblin"]["calls"],0)

    def test_public_analyze_and_private_state_isolation(self):
        from streamlit.testing.v1 import AppTest
        salt=b"0"*16
        digest=pbkdf2_hmac("sha256",b"fixture",salt,600000).hex()
        token=salt.hex()+":"+digest
        fixture={"identity":None,"errors":[],"evidence":[],"searches":0,"elapsed_sec":0,"input":"Example Games"}
        with tempfile.TemporaryDirectory() as path,patch.dict(os.environ,{"PUBLISHER_SIGNAL_PUBLIC_QA":"1","PUBLISHER_SIGNAL_DB":str(Path(path)/"private.sqlite"),"GEO_CHECKPOINT_DB":str(Path(path)/"geo.sqlite"),"GTM_SCOUT_DB":str(Path(path)/"scout.sqlite"),"APPGOBLIN_API_KEY":"synthetic-placeholder","APPGOBLIN_FREE_APPROVED":"1"}),patch("evidence_library.Bookmarks",side_effect=AssertionError("public route touched private bookmarks")),patch("geo_batch.render_geo_tab",side_effect=AssertionError("public route touched geo")),patch("gtm_scout_tab.render_gtm_scout",side_effect=AssertionError("public route touched Scout")),patch("signal_engine.Desk.research",return_value=fixture) as research,patch("qa_budget.PUBLIC_BUDGET",PublicBudget(gap=0)):
            at=AppTest.from_file("streamlit_app.py")
            at.secrets["PUBLISHER_SIGNAL_ACCESS"]=token
            # Simulate expired authentication; its private cached result must be removed.
            at.session_state["_signal_verified"]=digest
            at.session_state["_signal_expires"]=time.time()-10
            at.session_state["brief"]={"private":"SENSITIVE TEST FIXTURE"}
            at.run(timeout=30)
            self.assertFalse(at.exception)
            self.assertFalse(at.tabs)
            marker=next(item.value for item in at.sidebar.caption if item.value.startswith("Source build: "))
            self.assertRegex(marker,r"^Source build: [a-f0-9]{12}$")
            # Fingerprint is available on form render, without a provider call.
            research.assert_not_called()
            self.assertFalse(at.get("file_uploader"))
            with self.assertRaises(KeyError):
                at.session_state["brief"]
            self.assertTrue(any("Temporary public QA" in item.value for item in at.info))
            target=next(item for item in at.text_input if item.label.startswith("Android package ID"))
            target.set_value("example.app")
            next(item for item in at.button if item.label=="Research").click().run(timeout=30)
            self.assertFalse(at.exception)
            research.assert_called_once()
            self.assertFalse(research.call_args.kwargs["appgoblin_enabled"])
            self.assertIsNone(research.call_args.kwargs["reviewed_sources"])
            self.assertEqual(list(Path(path).iterdir()),[])

    def test_full_gate_can_be_restored_without_code_change(self):
        from streamlit.testing.v1 import AppTest
        salt=b"0"*16
        token=salt.hex()+":"+pbkdf2_hmac("sha256",b"fixture",salt,600000).hex()
        with patch.dict(os.environ,{"PUBLISHER_SIGNAL_PUBLIC_QA":"0"}),patch("signal_engine.Desk.research",side_effect=AssertionError("Full gate bypassed")):
            at=AppTest.from_file("streamlit_app.py")
            at.secrets["PUBLISHER_SIGNAL_ACCESS"]=token
            at.run(timeout=30)
            self.assertFalse(at.exception)
            self.assertFalse(any(item.label=="Research" for item in at.button))
            self.assertEqual(at.sidebar.text_input[0].label,"App passphrase")

if __name__=="__main__":
    unittest.main()
