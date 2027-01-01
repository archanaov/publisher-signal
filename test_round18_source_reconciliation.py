"""Cross-source eligibility instead of another format-template lane.
VocaLearn primary sources are real, exact public case/store observations;
all provider conflict metrics and article replay are synthetic and offline.
"""
import json, os, unittest
from unittest.mock import patch
from datetime import date,timedelta
from public_google import GooglePublic
from signal_engine import Desk,store_signals
from store_disclosure import child_audience_disclosed,merge_ad_disclosure
from pitch import ranked_suggest
from analyze_outreach import format_drafts
PKG="com.lb.vocalearn"
STORE="https://play.google.com/store/apps/details?id="+PKG
CASE="https://www.google.com/ads/publisher/stories/androiddeveloperlb/"
POLICY="https://support.google.com/googleplay/android-developer/answer/9893335?hl=en"
APP="VocaLearn - Listen and learn"
OWNER="AndroidDeveloperLB"
DESCRIPTION="This app is designed to help toddlers expand their vocabulary. Your child taps an animal icon to hear its name and authentic sound."
CASE_BODY="VocaLearn is a vocabulary flashcard game for toddlers. The earlier design offered a parent the choice of a single rewarded ad before thirty minutes of uninterrupted play. The publisher avoided banner ads during children's play. Portfolio revenue was not an exact-app figure."
CASE_ROW=dict(source=CASE,scope=APP,exact_app=True,monetization=True,acquisition=False,partner_case=True,read_mode="page text",date=None,_text=CASE_BODY)

def fake_provider(flag=False):
    d=date.today()-timedelta(days=10)
    # Real app evidence is public; ad/MAU values here deliberately synthetic.
    weeks=[{"Week beginning":str(d-timedelta(days=7*i)),"Weekly Active Users":30000,"Weekly Ad Revenue":100 if i>=4 else 40,"Weekly Installs":500} for i in range(8)]
    return dict(source="https://appgoblin.info/apps/fixture.app",summaries={"summary":{"market_status":"PUBLISHED","ad_supported":flag,"metrics":{"Estimated monthly active users":45000,"Estimated monthly installs":9000,"Estimated monthly ad revenue (USD)":1200}},"weekly_global_estimates":{"weeks":weeks},"sdk_scan":{"detections":{"Mediation":["admob"]}}})

class SourceReconciliationTests(unittest.TestCase):
    def test_real_child_audience_case_holds_even_with_positive_modeled_demand(self):
        def fetch(url):
            if url.endswith("robots.txt"):return b"User-agent: *\nAllow: /store"
            ld=dict(**{"@type":"SoftwareApplication"},operatingSystem="ANDROID",url=STORE,name=APP,author={"name":OWNER},description=DESCRIPTION)
            return ("<script type='application/ld+json'>"+json.dumps(ld)+"</script><p>Contains ads In-app purchases</p><h2>About this game</h2><p>"+DESCRIPTION+"</p><h2>Data safety</h2><p>Committed to follow the Play Families Policy</p>").encode()
        class G(GooglePublic):
            def cases(self,i):return [dict(CASE_ROW)]
        with patch("signal_engine.signals",return_value=fake_provider(True)),patch("public_partner.HUBS",[]):
            result=Desk(client_factory=lambda:object(),google_factory=lambda:G(fetch)).research(PKG,deep=True,economical=True,source_only=True)
        self.assertTrue(result['identity']['product_features']['child_directed'])
        self.assertTrue(result['identity']['ads_disclosed'])
        self.assertTrue(result['recommendation']['hold_outreach'])
        self.assertEqual(result['recommendation']['hold_reason'],'child_audience_eligibility')
        self.assertIn(POLICY,result['recommendation']['sources'])
        self.assertIn("No demand test until approved",result['recommendation']['decision']['validation'])
        self.assertIsNone(format_drafts(result))
    def test_audience_metadata_does_not_confuse_rating_review_or_parent_tool(self):
        for text in ("Rated Everyone. Family-friendly fun for all ages.","Our parental control monitors your child using a parent dashboard.","About this app\nAn adult accounting app.\nMore by Developer\nLearning games for kids.","About this app\nA puzzle.\nRatings and reviews\nMy child plays every day.","This app was not designed for young children.","About this app\nA calculator.\nRatings and reviews\nData safety\nCommitted to follow the Play Families Policy"):
            with self.subTest(text=text):self.assertFalse(child_audience_disclosed(text))
        for text in ("About this game\nInteractive learning games for preschoolers.",DESCRIPTION,"About this game\nAn alphabet app.\nData safety\nCommitted to follow the Play Families Policy\nRatings and reviews"):
            with self.subTest(text=text):self.assertTrue(child_audience_disclosed(text))
    def test_preview_disclosure_does_not_inherit_direct_identity_status(self):
        original=dict(ads_disclosed=False,store_read_mode="page text")
        new=dict(ads_disclosed=True,store_read_mode="search preview")
        merged=merge_ad_disclosure(original,new)
        self.assertTrue(merged['ads_disclosed']);self.assertEqual(merged['ad_disclosure_mode'],"search preview")
        result=ranked_suggest({"app":"Example Radio","source":STORE,**original,**merged},[],fake_provider(False))
        self.assertEqual(result['hold_reason'],'ad_inventory_conflict')
        merged=merge_ad_disclosure(merged,dict(ads_disclosed=True,store_read_mode="page text"))
        self.assertEqual(merged['ad_disclosure_mode'],"page text")
    def test_historical_case_and_negative_support_hold_without_verified_ads(self):
        # App is an example adult app, so only the inventory conflict gate applies.
        i=dict(app="Example Radio",source=STORE,ads_disclosed=False,store_read_mode="page text")
        case=dict(CASE_ROW,scope="Example Radio",_text="Example Radio introduced app-open ads and capped them twice daily. Ad revenue increased while retention stayed steady.")
        a=ranked_suggest(i,[case],fake_provider(False));self.assertEqual(a['hold_reason'],'ad_inventory_conflict');self.assertEqual(a['opener'],'')
        self.assertIn(CASE,a['sources'])
        # Only a provider negative + other ad indications is a conflict. Missing
        # provider flag cannot itself disqualify a historical hypothesis.
        ag=fake_provider();del ag['summaries']['summary']['ad_supported']
        self.assertNotEqual((ranked_suggest(i,[case],ag) or {}).get('hold_reason'),'ad_inventory_conflict')
    def test_verified_current_store_wins_support_but_model_yield_is_not_used(self):
        # Real independent holdout: Cifra Club has a current disclosed hybrid
        # model. Studio Sol case reports portfolio results rather than an app.
        i=dict(app="Cifra Club: Guitar chords",publisher="Studio Sol Comunicação Digital",source="https://play.google.com/store/apps/details?id=com.studiosol.cifraclub",ads_disclosed=True,iap_disclosed=True,store_read_mode="page text",ad_disclosure_mode="page text")
        case=dict(source="https://admob.google.com/home/resources/studio-sol-improves-ad-quality-with-admob-mediation/",scope=i['publisher'],exact_app=False,monetization=True,acquisition=False,partner_case=True,read_mode="page text",date=None,_text="Studio Sol compared mediation providers, tracking CTR and uninstall rate. It later tested extra waterfall calls and revenue increased. The case describes the studio results, not a named tested app.")
        report=fake_provider(False);before=json.dumps(report,sort_keys=True)
        result=ranked_suggest(i,[case],report)
        self.assertFalse(result.get('hold_outreach'))
        self.assertIn('source_conflicts',result['decision'])
        self.assertIn('exclude inconsistent',result['why'])
        self.assertNotIn('modeled_trend',result)
        self.assertNotIn('AdMob',result['linkedin_opener'])
        self.assertNotIn('AppGoblin',result['opener'])
        self.assertEqual(json.dumps(report,sort_keys=True),before)
        self.assertNotIn('40000',result['opener'])
    def test_full_desk_does_not_reintroduce_review_ad_badge(self):
        class C:
            def fetch(self,*a,**k):return {"results":[dict(url=STORE,title="Example Reader - Apps on Google Play",full_content="[Example Publisher](https://play.google.com/store/apps/dev?id=123)\n## About this app\nA reading tool.\n## Ratings and reviews\nAnother app contains ads.\n## Similar apps\nContains ads") ]}
            def search(self,*a,**k):return self.fetch()
            def fetch_articles(self,*a,**k):return {"results":[]}
        with patch('signal_engine.signals',return_value=None):
            result=Desk(client_factory=C).research(PKG,deep=True,economical=True)
        self.assertFalse(result['identity']['ads_disclosed'])
        self.assertEqual(result['recommendation']['level'],'qualification')
    def test_held_research_ui_suppresses_copy_ready_contact_drafts(self):
        from streamlit.testing.v1 import AppTest
        from qa_budget import PublicBudget
        i=dict(app=APP,publisher=OWNER,source=STORE,ads_disclosed=True,iap_disclosed=True,product_features={'child_directed':True})
        rec=ranked_suggest(i,[CASE_ROW],fake_provider(True))
        b=dict(input=PKG,identity=i,recommendation=rec,pitch=rec['opener'],errors=[],evidence=[],searches=0,elapsed_sec=0)
        with patch.dict(os.environ,{'PUBLISHER_SIGNAL_PUBLIC_QA':'1'}),patch('signal_engine.Desk.research',return_value=b),patch('qa_budget.PUBLIC_BUDGET',PublicBudget(gap=0)):
            at=AppTest.from_file('streamlit_app.py').run(timeout=30)
            next(x for x in at.text_input if x.label.startswith('Android package')).set_value(PKG)
            next(x for x in at.button if x.label=='Research').click().run(timeout=30)
            self.assertFalse(at.exception)
            self.assertFalse(any(x.label in {'Email subject','Detailed draft','LinkedIn opener (draft only)'} for x in at.text_area))
            self.assertTrue(any('child-directed' in x.value.casefold() for x in at.warning))
            self.assertTrue(any('Before outreach' in x.value and 'compliance team' in x.value for x in at.markdown))
