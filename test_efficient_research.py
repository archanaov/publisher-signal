import unittest
from unittest.mock import patch
from signal_engine import Desk, Search
from brief_cache import get,put,key
class Efficiency(unittest.TestCase):
    def test_rpc_budget_no_network_after_cap(self):
        s=Search();s.max_rpc=0
        with patch("signal_engine.urlopen") as request:
            with self.assertRaisesRegex(RuntimeError,"budget"):s.rpc("test",{})
            request.assert_not_called()
        self.assertTrue(s.budget_exhausted)
        self.assertFalse(s.rate_limited)
    def test_cache_does_not_store_partial_or_raw(self):
        c={};k=key("com.example.app","Ad monetization",True,True)
        brief={"identity":{"app":"Example"},"recommendation":{"angle":"Example"},"efficient_early_exit":True,"evidence":[{"_text":"discard","source":"https://example.com"}]}
        self.assertTrue(put(c,k,brief,now=0))
        self.assertNotIn("_text",get(c,k,now=1)["evidence"][0])
        self.assertIsNone(get(c,k,now=901))
        self.assertFalse(put(c,k,dict(brief,errors=["HTTP 429"]),now=0))
    @patch("signal_engine.signals",return_value=None)
    def test_direct_strong_case_skips_search(self,_):
        class NoGeneral:
            index=0;rate_limited=False
            def search(self,*args):raise AssertionError("Unexpected search")
        class Source:
            calls=2;errors=[]
            def listing(self,ident):return {"app":"Example Utility","publisher":"Example Studio","source":"https://play.google.com/store/apps/details?id="+ident,"ads_disclosed":True}
            def cases(self,ident):return [{"source":"https://admob.google.com/home/resources/example","scope":"Example Utility","exact_app":True,"monetization":True,"acquisition":False,"read_mode":"article extract","_text":"Example Utility increased app-open revenue by adjusting the mediation waterfall."}]
        res=Desk(NoGeneral,google_factory=Source).research("com.example.utility",deep=True,economical=True)
        self.assertTrue(res["efficient_early_exit"])
        self.assertEqual(res["search_rpc_calls"],0)
        self.assertEqual(res["recommendation"]["angle"],"Historical app-open auction strategy")

    def test_budget_reserves_verification_and_setup(self):
        s=Search();s.max_rpc=4
        self.assertTrue(s.can_call(1))
        self.assertFalse(s.can_call(2))
        s.index=3
        self.assertTrue(s.can_call())
        self.assertFalse(s.can_call(1))
        self.assertFalse(s.rate_limited)

    @patch("signal_engine.signals",return_value=None)
    def test_case_read_preserved_after_expensive_discovery(self,_):
        from test_website_research import STORE, SITE, ADS, PRIV, STORE_TEXT, HOME, AD_BODY, result
        case_url="https://advertising.inmobi.com/case-study/wordtrail"
        body=("Wordtrail Adventures is a mobile puzzle app developed by Trail Games. "
              "Wordtrail Adventures introduced native ads in its Help Center and increased ad revenue. "
              "The app's monetization strategy focused on user experience and higher eCPM.")
        class Bounded(Search):
            def __init__(self):
                super().__init__(); self.events=[]
            def rpc(self, method, params, notification=False):
                if self.index>=self.max_rpc:
                    raise AssertionError("Attempted an RPC after budget")
                self.index+=1
                if method!="tools/call":return {}
                name=params["name"];args=params["arguments"]
                self.events.append((name,args))
                if name=="web_search":
                    if "exact official Google Play" in args["objective"]:return {"structuredContent":{"results":[]}}
                    return {"structuredContent":{"results":[{"url":case_url,"title":"Wordtrail Adventures ad monetization case study","excerpts":[body]}]}}
                urls=args["urls"]
                mapping={STORE:STORE_TEXT,STORE+"&hl=en":STORE_TEXT,SITE:HOME,ADS:AD_BODY,PRIV:"Privacy policy for Trail Games. "*8,case_url:body}
                return {"structuredContent":{"results":[result(u,"Wordtrail Adventures",mapping[u]) for u in urls if u in mapping]}}
        c=Bounded()
        out=Desk(lambda:c).research("trail.word",deep=True,economical=True)
        self.assertLessEqual(out["search_rpc_calls"],10)
        self.assertTrue(any(e["source"]==case_url and not e.get("context_only") for e in out["evidence"]),out)
        self.assertTrue(any(r["url"]==case_url and r["status"]=="Matched article evidence" for r in out["article_results"]),out)
        self.assertFalse(any("budget reached" in e for e in out["errors"]))
        self.assertGreaterEqual(out["article_check"]["read"],1)
