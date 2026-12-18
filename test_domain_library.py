import io
import json
import unittest
from contextlib import contextmanager

from domain_library import Suffixes, parse_feed, build_directory, PSL, SOURCES, BudgetedReader

SUFFIXES = "com\nuk\nco.uk\napp\nweb.app\nck\n*.ck\n!www.ck\n" + "\n".join(f"xt{i}" for i in range(1100))

def payload(rows):
    return json.dumps({"sellers":rows}).encode()

def publisher(domain):
    return {"domain":domain,"seller_type":"PUBLISHER"}

class DomainTests(unittest.TestCase):
    def test_domains(self):
        s=Suffixes(SUFFIXES)
        self.assertEqual(s.domain("www.studio.co.uk"),"studio.co.uk")
        self.assertEqual(s.domain("studio.web.app"),"studio.web.app")
        self.assertEqual(s.domain("a.www.ck"),"www.ck")
        for value in ("https://studio.com/foo","studio.uk:99","web.app","aa.zzinvalid","localhost","1.2.3.4","a.facebook.com"):
            self.assertEqual(s.domain(value),"",value)

    def test_select_only_public_publishers(self):
        rows=[publisher("www.studio.com"),publisher("studio.com"),{**publisher("new.com"),"seller_type":"Publisher"},
              {**publisher("hide.com"),"is_confidential":1},
              {**publisher("other.com"),"seller_type":"INTERMEDIARY"},
              {**publisher("other2.com"),"seller_type":"BOTH"}]
        self.assertEqual(parse_feed(payload(rows),Suffixes(SUFFIXES)),{"studio.com","new.com"})

    def test_no_fixed_cap_and_partial_feed_rolls_back(self):
        @contextmanager
        def opener(url, max_bytes):
            if url==PSL:
                yield io.BytesIO(SUFFIXES.encode())
            elif url==SOURCES["Mintegral"]:
                yield io.BytesIO(payload([publisher("partial-feed.com")])[:-2])
            elif url==SOURCES["Unity"]:
                yield io.BytesIO(payload([publisher("studio-0.com"),publisher("unity-only.com")]))
            else:
                yield io.BytesIO(payload([publisher(f"studio-{i}.com") for i in range(10_100)]))
        result=build_directory(opener, ["AppLovin","Unity","Mintegral"])
        self.addCleanup(result._temp.cleanup)
        self.assertEqual(10_101,result.total)
        self.assertEqual({"Mintegral":"IncompleteJSONError"},result.failed)
        self.assertEqual((0, []),result.query("partial-feed.com"))
        self.assertEqual((1, [("studio-0.com", "AppLovin, Unity")]),result.query("studio-0.com"))
        self.assertEqual(2, result.query(feed="Unity", only_count=True)[0])
        self.assertEqual([("unity-only.com", "Unity")],result.query(page=102)[1])

    def test_download_budget(self):
        rdr=BudgetedReader(io.BytesIO(b"12345"),4)
        self.assertEqual(rdr.read(0),b"")
        self.assertEqual(rdr.read(3),b"123")
        with self.assertRaises(ValueError):
            rdr.read(3)
