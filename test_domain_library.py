import json
import unittest
from domain_library import Suffixes, parse_feed, build_directory, LIMIT, PSL, SOURCES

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
        rows=[publisher("www.studio.com"),publisher("studio.com"),
              {**publisher("hide.com"),"is_confidential":1},
              {**publisher("other.com"),"seller_type":"INTERMEDIARY"},
              {**publisher("other2.com"),"seller_type":"BOTH"}]
        self.assertEqual(parse_feed(payload(rows),Suffixes(SUFFIXES)),{"studio.com"})
    def test_capped_unique_and_partial(self):
        def fetch(url, max_bytes):
            if url==PSL: return SUFFIXES.encode()
            if url==SOURCES["Mintegral"]: raise TimeoutError()
            return payload([publisher(f"studio-{i}.com") for i in range(LIMIT+100)])
        result=build_directory(fetch)
        self.assertEqual(LIMIT,len(result["domains"]))
        self.assertEqual(LIMIT+100,result["eligible"])
        self.assertEqual(["Mintegral"],result["failed"])
        self.assertTrue(all(src==("AppLovin","Unity") for _,src in result["domains"]))
