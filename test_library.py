import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from evidence_library import Bookmarks

class LibraryChecks(unittest.TestCase):
    def test_save_find_and_update(self):
        with TemporaryDirectory() as temp:
            b=Bookmarks(Path(temp)/"db.sqlite")
            self.assertEqual(b.find(),[])
            b.save("https://example.org/article","article","Studio","Mixed","App, India","2026-07-01","Historical")
            self.assertEqual(b.find("India")[0]["publisher"],"Studio")
            self.assertEqual(b.find("Other"),[])
            b.save("https://example.org/article","article","Studio","Monetization","App, India","","Updated")
            self.assertEqual(len(b.find("India")),1)
            self.assertEqual(b.find("India")[0]["note"],"Updated")
    def test_bad_url(self):
        with TemporaryDirectory() as temp:
            b=Bookmarks(Path(temp)/"db.sqlite")
            with self.assertRaises(ValueError):
                b.save("javascript:alert(1)","article","Studio","Other","","","note")
