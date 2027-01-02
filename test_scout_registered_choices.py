import tempfile,os,time,unittest
from unittest.mock import patch
from hashlib import pbkdf2_hmac
import gtm_scout_core as core
import gtm_scout_feed as feed
import gtm_scout_tab as tab
import scout_auto as auto
import scout_shared as shared
from scout_outreach import audience
from test_scout_appads import registered
from test_scout_auto import app_brief
from test_scout_shared import Fixture

PUB="Example Publisher"
DOMAIN="apps.example.org"
AUTH="https://"+DOMAIN+"/app-ads.txt"
def hired():
    return feed.make_card("New relevant opening (first seen)","Official careers",PUB,"https://jobs.lever.co/example/3c0e6962-1823-4b79-af8a-c1ad9c4d662b",core.now(),role="Ad Monetization Manager",ownership_source="https://example.org/careers",event="role1")
def seller(kind="New publisher-domain authorization"):
    return feed.make_card(kind,"Seller",PUB,AUTH,core.now(),event="hash",programmatic_evidence=AUTH,relationship="DIRECT")
def report(ident,domain=DOMAIN,mau=8000,company=PUB):
    r=app_brief(dict(app=ident,company=company,store="https://play.google.com/store/apps/details?id="+ident,bundle=ident),mau)
    r.update(errors=[],searches=0,elapsed_sec=0,evidence=[],efficient_early_exit=True)
    r["identity"]["website_links"]=[{"role":"website","url":"https://"+domain+"/"}]
    return r

class RegisteredChoices(unittest.TestCase):
    def setUp(self):
        self.c=core.db(":memory:");feed.init(self.c);self.addCleanup(self.c.close)
        _,self.one=registered(self.c,1,DOMAIN,PUB)
        _,self.two=registered(self.c,2,"other.example.org",PUB)
        _,self.other=registered(self.c,3,DOMAIN,"Unrelated Publisher")
        self.c.commit()
    def test_company_choices_and_domain_scoped_automatic_candidate(self):
        self.assertEqual(set(auto.registered_choices(self.c,hired(),tab.publisher_key)),{self.one,self.two})
        self.assertFalse(auto.candidate_bundle(self.c,hired(),tab.publisher_key))
        self.assertEqual(set(auto.registered_choices(self.c,seller(),tab.publisher_key)),{self.one})
        self.assertEqual(auto.candidate_bundle(self.c,seller(),tab.publisher_key),self.one)
    def test_domain_scope_must_be_reconfirmed_in_refreshed_listing(self):
        for x in (seller(),seller("New direct app-ads authorization"),dict(seller("New exact app-domain authorization"),bundle=self.one,store=report(self.one)["identity"]["source"]),dict(seller("New direct app-ads authorization"),bundle=self.one,store=report(self.one)["identity"]["source"])):
            self.assertTrue(audience(report(self.one),x)["qualified"])
            self.assertFalse(audience(report(self.two,"other.example.org"),x)["qualified"])
            self.assertFalse(audience(report(self.one,"other.example.org"),dict(x,bundle=self.one))["qualified"])
            r=report(self.one);r["identity"]["website_links"][0]["role"]="privacy policy"
            self.assertFalse(audience(r,x)["qualified"])
            r["identity"]["website_links"]=[]
            self.assertFalse(audience(r,x)["qualified"])
    def test_paid_ad_plan_is_exact_store_inventory_not_preview_or_sibling(self):
        from revenue_model import paid_ad_plan
        r=report(self.one)
        i=r["identity"];i.update(app="Demo",store_id=self.one,ads_disclosed=False)
        i["paid_ad_plan"]=paid_ad_plan("Demo (with ads). Demo (no ads). Your payment automatically renews monthly.","Demo",i["source"],"page text")
        self.assertTrue(i["paid_ad_plan"])
        self.assertTrue(audience(r,hired())["qualified"])
        i["paid_ad_plan"]["source"]="https://play.google.com/store/apps/details?id="+self.two
        self.assertFalse(audience(r,hired())["qualified"])
        i.update(ads_disclosed=True,ad_disclosure_mode="search preview")
        self.assertFalse(audience(r,hired())["qualified"])
    def test_authenticated_choice_researches_selected_app_and_never_inherits_confirmed_audience(self):
        from streamlit.testing.v1 import AppTest
        fixture=Fixture()
        x=hired();feed.append_cards(self.c,[x])
        fixture.state["scout_state"].update(shared.snapshot(self.c))
        rpc=shared.RPC("https://abcdefghijklmnopqrst.supabase.co","fixture-key",fixture.transport)
        salt=b"0"*16;token=salt.hex()+":"+pbkdf2_hmac("sha256",b"fixture",salt,600000).hex()
        def research(target,**kwargs):
            self.assertIn(target,{self.one,self.two})
            return report(target,DOMAIN if target==self.one else "other.example.org",mau=1000)
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{"PUBLISHER_SIGNAL_DB":tmp+"/book.sqlite"}),patch("scout_shared.configuration",return_value=rpc),patch.object(core.Net,"raw",side_effect=AssertionError("No network")),patch("signal_engine.Desk.research",side_effect=research) as call:
            at=AppTest.from_file("streamlit_app.py");at.secrets["PUBLISHER_SIGNAL_ACCESS"]=token
            at.run(timeout=30);at.sidebar.text_input[0].set_value("fixture");at.sidebar.button[0].click().run(timeout=30)
            k=tab.lead_id(x);at.button(key="scout_research_"+k).click().run(timeout=30)
            self.assertFalse(at.exception);self.assertEqual(call.call_count,0)
            at.selectbox(key="scout_registered_choice_"+k).select(self.two).run(timeout=30)
            self.assertEqual(at.text_input(key="scout_research_target_"+k).value,self.two)
            self.assertEqual(call.call_count,0)
            at.number_input[0].set_value(6001)
            next(w for w in at.checkbox if w.label.startswith("I have direct publisher")).check()
            at.button(key="scout_research_go_"+k).click().run(timeout=30)
            self.assertFalse(at.exception);self.assertEqual(call.call_args.args[0],self.two)
            self.assertTrue(any(w.label=="Email draft (review and copy)" for w in at.text_area))
            at.selectbox(key="scout_registered_choice_"+k).select(self.one).run(timeout=30)
            self.assertEqual(at.number_input[0].value,0)
            self.assertFalse(any(w.label=="Email draft (review and copy)" for w in at.text_area))
            at.button(key="scout_research_go_"+k).click().run(timeout=30)
            self.assertFalse(at.exception);self.assertEqual(call.call_args.args[0],self.one)
            self.assertFalse(any(w.label=="Email draft (review and copy)" for w in at.text_area))
            self.assertTrue(any("audience threshold not established" in w.value for w in at.markdown))
            self.assertEqual(call.call_count,2)
        self.assertFalse(fixture.budget)

if __name__=="__main__":unittest.main()
