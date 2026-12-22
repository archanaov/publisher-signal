import csv
import io
import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
from geo_batch import *
from geo_batch import _empty

class MockAPI:
    def __init__(self,cp,digest,crash=None):
        self.cp=cp;self.digest=digest;self.calls=0;self.sent=[];self.crash=crash;self.exhausted=False
    def fetch(self,app_id):
        self.calls+=1;self.sent.append(app_id)
        snapshot=self.cp.load(self.digest)
        assert snapshot.cache[app_id]["status"]=="manual_review", "claim not committed before call"
        if self.crash and self.calls==1:
            raise self.crash
        return _empty(app_id,"unavailable","offline mock")

class CheckpointTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.path=Path(self.tmp.name)/"private"/"geo.sqlite3"
        self.cp=Checkpoint(self.path)
        self.ids=["com.a.app","1234567890","com.a.app","1.23E+09","com.b.app"]
        self.d=self.cp.start(self.ids)
        self.sleep=patch("geo_batch.time.sleep",lambda seconds:None);self.sleep.start()
    def tearDown(self):
        self.sleep.stop();self.tmp.cleanup()
    def test_commit_before_and_after_and_mode(self):
        api=MockAPI(self.cp,self.d)
        self.cp.run(self.d,api,1)
        reloaded=Checkpoint(self.path).load(self.d)
        self.assertEqual(reloaded.cache["com.a.app"]["status"],"unavailable")
        self.assertEqual(api.sent,["com.a.app"])
        self.assertEqual(os.stat(self.path).st_mode&0o777,0o600)
        self.assertEqual(Checkpoint(self.path).latest(),self.d)
    def test_crash_never_retries_inflight(self):
        api=MockAPI(self.cp,self.d,crash=KeyboardInterrupt())
        with self.assertRaises(KeyboardInterrupt): self.cp.run(self.d,api)
        restored=Checkpoint(self.path)
        batch=restored.load(self.d)
        self.assertEqual(batch.cache["com.a.app"]["status"],"manual_review")
        self.assertEqual(batch.pending(),["1234567890","com.b.app"])
        api2=MockAPI(restored,self.d);restored.run(self.d,api2)
        self.assertEqual(api2.sent,["1234567890","com.b.app"])
        self.assertEqual([r["bundle_id"] for r in restored.load(self.d).rows()],self.ids)
    def test_stop_halts_without_retrying(self):
        api=MockAPI(self.cp,self.d,crash=StopBatch("Stopped on HTTP 429."))
        halt=self.cp.run(self.d,api)
        self.assertEqual(halt,"Stopped on HTTP 429.")
        self.assertEqual(api.calls,1)
        self.assertEqual(self.cp.load(self.d).cache["com.a.app"]["status"],"manual_review")
        self.assertEqual(self.cp.load(self.d).pending(),["1234567890","com.b.app"])
    def test_lock_prevents_parallel_run(self):
        self.assertTrue(self.cp.acquire("first"))
        a=MockAPI(self.cp,self.d)
        self.assertIn("Another chunk",self.cp.run(self.d,a))
        self.assertEqual(a.calls,0)
        self.cp.release("first")
    def test_distinct_duplicate_claim_is_rejected(self):
        self.assertTrue(self.cp.acquire("owner"))
        self.assertIsNotNone(self.cp.claim(self.d,"com.a.app","owner"))
        self.assertIsNone(self.cp.claim(self.d,"com.a.app","owner"))
        self.cp.release("owner")
    def test_csv_restore_to_new_runtime(self):
        self.cp.run(self.d,MockAPI(self.cp,self.d),1)
        blob=self.cp.export(self.d).decode("utf-8-sig")
        other=Checkpoint(Path(self.tmp.name)/"other"/"geo.sqlite3")
        d2=other.import_csv(blob)
        restored=other.load(d2)
        self.assertEqual(restored.ids,self.ids)
        self.assertEqual(restored.pending(),["1234567890","com.b.app"])
        self.assertIn("restored from user-downloaded CSV",restored.cache["com.a.app"]["reason"])
        api=MockAPI(other,d2);other.run(d2,api)
        self.assertEqual(api.sent,["1234567890","com.b.app"])
    def test_old_backup_does_not_erase_existing_attempt(self):
        blob=self.cp.export(self.d).decode("utf-8-sig")
        self.cp.run(self.d,MockAPI(self.cp,self.d),1)
        self.cp.import_csv(blob)
        self.assertNotIn("com.a.app",self.cp.load(self.d).pending())
    def test_inflight_roundtrip(self):
        self.cp.acquire("owner")
        self.cp.claim(self.d,"com.a.app","owner")
        self.cp.release("owner")
        other=Checkpoint(Path(self.tmp.name)/"other"/"geo.sqlite3")
        d2=other.import_csv(self.cp.export(self.d).decode("utf-8-sig"))
        self.assertEqual(other.load(d2).cache["com.a.app"]["status"],"manual_review")
        self.assertNotIn("com.a.app",other.load(d2).pending())
    def test_checkpoint_projection_drops_raw_fields(self):
        self.cp.acquire("owner");self.cp.claim(self.d,"com.a.app","owner")
        self.cp.finish(self.d,"com.a.app",_empty("com.a.app","estimated","mock")|{"raw":"secret-marker","token":"secret-marker"})
        self.cp.release("owner")
        self.assertNotIn(b"secret-marker",self.path.read_bytes())
    def test_invalid_csv_rejected(self):
        with self.assertRaises(ValueError):self.cp.import_csv("id,status\ncom.a.app,success")
    def test_duplicate_conflicting_import_rejected(self):
        text=self.cp.export(self.d).decode("utf-8-sig")
        lines=list(csv.DictReader(io.StringIO(text)))
        lines[2]["reason"]="tampered"
        out=io.StringIO();w=csv.DictWriter(out,fieldnames=FIELDNAMES);w.writeheader();w.writerows(lines)
        with self.assertRaisesRegex(ValueError,"Conflicting duplicate"):
            self.cp.import_csv(out.getvalue())

if __name__=="__main__": unittest.main()
