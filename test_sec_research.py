import unittest,json
from datetime import date
from unittest.mock import patch
from sec_research import SecDesk, resolve_issuer, recent_results, exhibit_names, FilingText
from signal_engine import Desk
from pitch import ranked_suggest

INDEX={"0":{"title":"EXAMPLE PUBLISHING CO","cik_str":123},"1":{"title":"EXAMPLE PUBLISHING HOLDINGS CORP","cik_str":456}}
class TestSec(unittest.TestCase):
    def test_issuer_exact(self):
        self.assertEqual(resolve_issuer(INDEX,"The Example Publishing Company")["cik_str"],123)
        self.assertIsNone(resolve_issuer(INDEX,"Example Publishing Mobile LLC"))
        self.assertIsNone(resolve_issuer(INDEX,"Example Publishing LLC"))
        self.assertIsNone(resolve_issuer(INDEX,"Example"))
        self.assertEqual(resolve_issuer({"1":{"title":"SAMPLE INC","cik_str":987}},"Sample, Inc.")["cik_str"],987)
        self.assertIsNone(resolve_issuer({"1":{"title":"SAMPLE INC","cik_str":987}},"Sample"))
        self.assertIsNone(resolve_issuer(dict(INDEX, **{"3":{"title":"Example Publishing Co","cik_str":777}}),"Example Publishing"))
    def test_exhibits(self):
        d={"directory":{"item":[{"name":"primary.htm"},{"name":"ex99-1.htm"},{"name":"pressrelease.htm"},{"name":"../secret.html"},{"name":"pic.jpg"}]}}
        self.assertEqual(exhibit_names(d,"primary.htm"),["pressrelease.htm","ex99-1.htm"])
    def test_direct_results_no_known_report_url(self):
        data={"name":"EXAMPLE PUBLISHING CO","filings":{"recent":{"form":["8-K"],"filingDate":["2026-11-04"],"accessionNumber":["0000000123-26-000001"],"primaryDocument":["main.htm"],"items":["2.02"]}}}
        def fetch(url):
            if url.endswith("company_tickers.json"):return json.dumps(INDEX).encode()
            if url.endswith("CIK0000000123.json"):return json.dumps(data).encode()
            if url.endswith("index.json"):return b'{"directory":{"item":[{"name":"release-earnings.htm"}]}}'
            if url.endswith("release-earnings.htm"):return b'<h1>Example Publishing Reports Third-Quarter 2026 Results</h1><p>Digital advertising revenues increased 12 percent year-over-year. Print advertising revenues decreased 4 percent. The company disclosed these figures for the third quarter of 2026.</p>'
            raise AssertionError(url)
        from unittest.mock import patch
        # date.today in environment is the scheduled date; inject a fixed period for regression repeatability
        with patch("sec_research.recent_results",side_effect=lambda d:recent_results(d,today=date(2026,12,22))):
            out=SecDesk(fetch).find("Example Publishing Company","Example Reader")
        self.assertEqual(out[0]["period"],"Q3 2026")
        self.assertEqual(out[0]["business_signal"],"advertising_growth")
        self.assertEqual(out[0]["signal_segment"],"digital advertising business")
        self.assertEqual(out[0]["reported_change"]["percent"],12.0)
        self.assertFalse(out[0]["exact_app"])
    def test_report_qualifies_without_ad_proof(self):
        row={"business_report":True,"business_signal":"advertising_growth","scope":"Example Publishing","date":"2026-11-04","period":"Q3 2026","signal_segment":"digital advertising business","source":"https://www.sec.gov/example","read_mode":"page text"}
        identity={"app":"Example Reader","publisher":"Example Publishing","source":"https://apps.apple.com/example","ads_disclosed":False}
        got=ranked_suggest(identity,[row])
        self.assertEqual(got["level"],"qualification")
        self.assertIn("Q3 2026",got["linkedin_opener"])
        self.assertIn("Is improving in-app ad yield",got["linkedin_opener"])

class TestParentRefresh(unittest.TestCase):
    def test_old_cik_hint_requires_current_exact_exhibit_row(self):
        data={"name":"EXAMPLE PUBLISHING HOLDINGS CORP","filings":{"recent":{"form":["10-K"],"filingDate":["2026-02-10"],"accessionNumber":["0000000456-26-000001"]}}}
        child="Example Audio, LLC"
        def run(name):
            def fetch(url):
                if url.endswith("CIK0000000456.json"):return json.dumps(data).encode()
                if url.endswith("index.json"):return b'{"directory":{"item":[{"name":"exhibit211-20251231.htm"}]}}'
                if url.endswith("exhibit211-20251231.htm"):return f"<h1>EXAMPLE PUBLISHING HOLDINGS CORP</h1><h2>SUBSIDIARIES</h2><table><tr><td>{name}</td><td>Delaware</td></tr></table>".encode()
                raise AssertionError(url)
            return SecDesk(fetch).find_parent(child,"456")
        self.assertEqual(run("Example Audio LLC")["cik"],"456")
        self.assertIsNone(run("Example Audio LLC Services"))
        self.assertIsNone(run("Different Audio LLC"))
