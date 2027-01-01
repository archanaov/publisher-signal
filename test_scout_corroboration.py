"""Different URLs and hosted role boards do not prove independent signals."""
import os,tempfile,unittest
from datetime import date
from hashlib import pbkdf2_hmac
from unittest.mock import patch
import gtm_scout_core as core,gtm_scout_feed as feed,gtm_scout_tab as tab
from scout_priority import evaluate
from test_scout_auto import card,app_brief
from test_scout_shared import Fixture
import scout_shared as shared

def opening(x,owner):
    return feed.make_card("New relevant opening (first seen)","Reviewed careers board",x["company"],"https://jobs.lever.co/publisher/adops",core.now(),role="Ad Monetization Manager",ownership_source=owner,publication_date=str(date.today()),event="job-id")

def authorization(x,domain):
    return feed.make_card("New publisher-domain authorization","Seller",x["company"],f"https://{domain}/app-ads.txt",core.now(),seller_source="https://seller.example/sellers.json",relationship="DIRECT",scope="Developer-domain only",programmatic_evidence=f"https://{domain}/app-ads.txt",event="seller-match",publication_date=str(date.today()))

class Corroboration(unittest.TestCase):
    def test_same_publisher_controlled_sites_not_independent(self):
        x=dict(card(1,"Observed chart rise"),source="https://news.publisher.co.uk/app")
        y=opening(x,"https://careers.publisher.co.uk")
        self.assertTrue(feed.actionable(y))
        self.assertEqual(evaluate(x,[y]),evaluate(x))
        self.assertTrue(evaluate(x,[opening(x,"https://another.co.uk")])["corroborated"])
    def test_same_owner_other_domain_cannot_boost_app(self):
        x=card(1,"Observed chart rise");x.pop("seller_source")
        y=authorization(x,"sibling.example")
        self.assertTrue(feed.actionable(y))
        self.assertEqual(evaluate(x,[y],app_domain="owner.example"),evaluate(x))
        self.assertEqual(evaluate(x,[y]),evaluate(x))
        r=evaluate(x,[authorization(x,"owner.example")],app_domain="owner.example")
        self.assertTrue(r["corroborated"])
        self.assertIn("publisher-level",r["reason"])
    def test_seller_join_source_already_used(self):
        x=card(1)
        y=feed.make_card("Recent official commercial news","Official",x["company"],"https://news.seller.example/news",core.now(),publication_date=str(date.today()),programmatic_evidence="https://seller.example/sellers.json",event="news")
        self.assertTrue(feed.actionable(y))
        self.assertEqual(evaluate(x,[y]),evaluate(x))
    def test_authenticated_rank_preserves_good_corroboration_and_qualification(self):
        from streamlit.testing.v1 import AppTest
        # Incorrect dual-source score used to elevate app1 from 95 to 113,
        # above equally recent app2 (95+18). Genuine independent app2
        # support is separate from its own publisher-controlled sources.
        one=dict(card(1,"Observed chart rise",company="Zulu owner"),source="https://news.ownerone.co.uk/app")
        two=dict(card(2,"Observed chart rise",company="Alpha owner"),source="https://chart.example/app2")
        fix=Fixture()
        fix.state["scout_state"]["cards"]=[one,opening(one,"https://careers.ownerone.co.uk"),two,opening(two,"https://publisher2.co.uk")]
        rpc=shared.RPC("https://abcdefghijklmnopqrst.supabase.co","fixture-key",fix.transport)
        salt=b"0"*16;token=salt.hex()+":"+pbkdf2_hmac("sha256",b"fixture",salt,600000).hex()
        choices={one["bundle"]:one,two["bundle"]:two}
        self.assertGreater(evaluate(two,fix.state["scout_state"]["cards"])["score"],evaluate(one,fix.state["scout_state"]["cards"])["score"])
        def research(bundle):return app_brief(choices[bundle],8001 if bundle==two["bundle"] else 7000)
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{"PUBLISHER_SIGNAL_DB":tmp+"/book.sqlite","SCOUT_AUTO_LIMIT":"2"}),patch("scout_shared.configuration",return_value=rpc),patch("scout_shared.run",return_value={"status":"completed","result":{}}),patch.object(core.Net,"raw",side_effect=AssertionError("No network")),patch("scout_auto.free_ready",return_value=True),patch("scout_auto.default_research",side_effect=research) as mock:
            at=AppTest.from_file("streamlit_app.py");at.secrets["PUBLISHER_SIGNAL_ACCESS"]=token
            at.run(timeout=30);at.sidebar.text_input[0].set_value("fixture");at.sidebar.button[0].click().run(timeout=30)
            at.button(key="scout_run_today").click().run(timeout=30)
            self.assertFalse(at.exception)
            self.assertEqual([c.args[0] for c in mock.call_args_list],[two["bundle"],one["bundle"]])
            self.assertTrue(any("1 qualified, draft-ready" in x.value for x in at.caption))
            self.assertEqual(sum(x.label=="Email draft" for x in at.text_area),1)
            at.run(timeout=30);self.assertEqual(mock.call_count,2)
        self.assertFalse(fix.budget)
if __name__=="__main__":unittest.main()
