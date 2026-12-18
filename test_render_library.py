import json
import tempfile
import unittest
from pathlib import Path
from evidence_library import Bookmarks

class BackupTests(unittest.TestCase):
    def test_backup_restore_keeps_existing(self):
        with tempfile.TemporaryDirectory() as temp:
            a,b=(Bookmarks(Path(temp)/name) for name in ('a.db','b.db'))
            a.save('https://example.com/case','Case','Game Lab','Monetization','JP','2025-01-01','Original')
            self.assertEqual(b.restore(a.backup()),1)
            b.save('https://example.com/case','Case','Game Lab','Monetization','JP','2025-01-01','Updated')
            self.assertEqual(b.restore(a.backup()),0)
            self.assertEqual(b.find()[0]['note'],'Updated')
    def test_invalid_restore_atomic(self):
        with tempfile.TemporaryDirectory() as temp:
            a=Bookmarks(Path(temp)/'a.db')
            a.save('https://example.com/case','Case','Test','Other','','','')
            data=json.loads(a.backup())
            data['bookmarks'].append(dict(data['bookmarks'][0],url='http://invalid.test'))
            with self.assertRaises(ValueError):
                a.restore(json.dumps(data).encode())
            self.assertEqual(len(a.find()),1)
