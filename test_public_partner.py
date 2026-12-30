import unittest
from public_partner import PartnerPublic
from unittest.mock import patch

class PartnerCaseTests(unittest.TestCase):
    def setUp(self):
        self.host="https://www.moloco.com"
        self.hub=self.host+"/customers"
        self.case=self.host+"/case-studies/example-app"
        self.identity={"app":"Example App","publisher":"Example Company","store_id":"com.example.app"}
        self.body=("Example App implemented rewarded ads. Ad revenue grew. The team used a lightweight ad integration. "*6)
    def run_case(self,html,robots="User-agent: *\nAllow: /",links=None):
        files={self.host+"/robots.txt":robots,self.hub:links or '<a href="/case-studies/example-app">Example App</a>',self.case:html}
        seen=[]
        def fetch(url):
            seen.append(url)
            return files[url].encode()
        with patch("public_partner.HUBS",[(self.hub,"/case-studies/","Moloco")]):
            found=PartnerPublic(fetch=fetch).cases(self.identity)
        return found,seen
    def test_exact(self):
        found,seen=self.run_case("<title>Example App ad revenue</title><main>"+self.body+"</main>")
        self.assertEqual(len(found),1)
        self.assertEqual(found[0]["source"],self.case)
        self.assertTrue(found[0]["exact_app"])
        self.assertEqual(found[0]["read_mode"],"page text")
        self.assertEqual(seen,[self.host+"/robots.txt",self.hub,self.host+"/robots.txt",self.case])
    def test_preview_only_and_other_app(self):
        for text in ("Other App implemented rewarded ads. Ad revenue grew. "*8,"Example App launched new in-app purchases. "*8):
            found,_=self.run_case("<title>Example App ad revenue</title><main>"+text+"</main>")
            self.assertFalse(found)
    def test_restriction(self):
        found,seen=self.run_case("<title>Example App</title><meta name='robots' content='noai'><main>"+self.body+"</main>")
        self.assertFalse(found)
        found,seen=self.run_case("<title>Example App</title><main>"+self.body+"</main>","User-agent: *\nDisallow: /case-studies/")
        self.assertFalse(found)
        self.assertNotIn(self.case,seen)
    def test_unrelated_or_cross_origin_link_not_read(self):
        found,seen=self.run_case("",links='<a href="https://other.example/case-studies/example-app">Example App</a><a href="/case-studies/unrelated">Other Case</a>')
        self.assertFalse(found)
        self.assertEqual(seen,[self.host+"/robots.txt",self.hub])
