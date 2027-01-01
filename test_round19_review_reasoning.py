"""Independently checked sparse-case review evidence and actual app entry tests.
Public review narratives below are paraphrased, and reviewer identities omitted.
Provider statistics are synthetic, not live app estimates.
"""
import json,os,unittest
from datetime import date,timedelta
from unittest.mock import patch
from public_google import GooglePublic
from signal_engine import Desk,exact_listing
from pitch import ranked_suggest
from store_review_reasoning import review_evidence,merge_review_evidence
from analyze_outreach import format_drafts
PKG="sun.way2sms.hyd.com"
STORE="https://play.google.com/store/apps/details?id="+PKG
APP="Way2News Daily News App"
OWNER="Way2News Private Limited"
DESCRIPTION="Way2News is an Indian hyperlocal short news app. Read daily news in local languages, browse local news updates, articles and videos. Get live cricket updates and current affairs."
REVIEW="""Ratings and reviews
December 8, 2026
While swiping, ads autoplay with sound. I don't want the sound in a silent place.
20 people found this review helpful
Did you find this review helpful?
Yes
No
Way2News Private Limited
December 8, 2026
We appreciate your feedback about autoplay ads and understand the concern about sound in quiet places. Advertising keeps the app free.
See all reviews
What’s new
Introducing News Reels.
"""
ANGLE="Recent ad feedback: autoplay ad sound"
# A distinct real app's publicly dated review/reply are old by the current
# January 2027 benchmark; the time of reading is not the feedback date.
OTHER="https://play.google.com/store/apps/details?id=net.metapps.naturesounds"
OTHER_OLD="""Ratings and reviews
20 May 2026
The ads take many clicks to get through, which is annoying.
Did you find this helpful?
Yes
No
Maple Media
23 June 2026
Thanks for the feedback. If the ads are hard to close please contact support.
See all reviews
"""

class ReviewReasoning(unittest.TestCase):
    def setUp(self):
        # Freeze the independent public benchmark's as-of date; future runs
        # must not accidentally turn this historical fixture into fresh data.
        class BenchmarkDate(date):
            @classmethod
            def today(cls):return cls(2027,1,1)
        clock=patch('store_review_reasoning.date',BenchmarkDate)
        clock.start();self.addCleanup(clock.stop)
    def test_actual_way2news_store_acknowledgment_derived_without_names_or_quotes(self):
        findings=review_evidence(REVIEW,OWNER,STORE,date(2027,1,1))
        self.assertEqual(findings,[dict(family="audio",report_count=1,publisher_acknowledged=True,latest_date="2026-12-08",source=STORE)])
        self.assertNotIn("swiping",str(findings));self.assertNotIn("Way2News Private Limited",str(findings))
    def test_no_single_complaint_fake_speaker_old_or_resolved(self):
        for bad in (REVIEW.replace(OWNER,"Not the publisher"),REVIEW.replace("December 8, 2026","December 8, 2025"),
                    REVIEW.replace("We appreciate your feedback about autoplay ads and understand the concern about sound in quiet places.","Thanks. Please email support."),
                    REVIEW.replace("We appreciate your feedback about autoplay ads and understand the concern about sound in quiet places.","Thanks for the feedback; we have fixed the autoplay ads and sound issue."),
                    REVIEW.replace("Ratings and reviews","Similar apps"),REVIEW.replace("20 people found this review helpful\nDid you find this review helpful?","reviewer claims the publisher replied")):
            self.assertFalse(review_evidence(bad,OWNER,STORE,date(2027,1,1)),bad)
        self.assertFalse(review_evidence(OTHER_OLD,"Maple Media",OTHER,date(2027,1,1)))
        self.assertEqual(review_evidence(OTHER_OLD,"Maple Media",OTHER,date(2026,7,1))[0]['family'],'dismissal')
    def test_two_distinct_recent_dates_and_duplicate_extract_do_not_inflate(self):
        recent=date(2027,1,1)-timedelta(days=8);earlier=recent-timedelta(days=3)
        body=lambda day,text:day.strftime('%B %d, %Y')+'\n'+text+'\nDid you find this helpful?\nYes\nNo\n'
        one=body(recent,"There are too many ads after every click.")
        two=body(earlier,"Ads every time I tap, it's annoying.")
        self.assertFalse(review_evidence("Ratings and reviews\n"+one+one,OWNER,STORE))
        findings=review_evidence("Ratings and reviews\n"+one+two,OWNER,STORE)
        self.assertEqual(findings[0]['family'],'frequency');self.assertEqual(findings[0]['report_count'],2)
        self.assertEqual(merge_review_evidence(findings,findings)[0]['report_count'],2)
    def test_public_direct_google_desk_reads_review_section_and_picks_guarded_test(self):
        def fetch(url):
            if url.endswith('robots.txt'):return b'User-agent: *\nAllow: /store'
            ld=dict(**{'@type':'SoftwareApplication'},operatingSystem='ANDROID',url=STORE,name=APP,author={'name':OWNER},description=DESCRIPTION)
            return ('<script type="application/ld+json">'+json.dumps(ld)+'</script><p>Contains ads</p><h2>About this app</h2><p>'+DESCRIPTION+'</p>'+''.join('<div>'+line+'</div>' for line in REVIEW.splitlines())).encode()
        class G(GooglePublic):
            def cases(self,identity):return []
        with patch('signal_engine.signals',return_value=None),patch('public_partner.HUBS',[]):
            r=Desk(lambda:object(),google_factory=lambda:G(fetch)).research(PKG,deep=True,economical=True,source_only=True)
        d=r['recommendation'];self.assertEqual(d['angle'],ANGLE,str(r))
        self.assertIn("your team acknowledge feedback",d['linkedin_opener']);self.assertIn("audio controls",d['linkedin_opener']);self.assertNotIn("AdMob",d['linkedin_opener']);self.assertNotIn("20 people",str(r))
        self.assertIn('unwanted audio complaints',d['decision']['validation']);self.assertIn('not evidence of a widespread',d['why'])
        self.assertIn('unwanted audio complaints',format_drafts(r)['email']);self.assertNotIn('unwanted audio complaints',format_drafts(r)['linkedin'])
    def test_actual_general_article_read_and_preview_boundary(self):
        listing='[Way2News Private Limited](https://play.google.com/store/apps/dev?id=123)\nContains ads\n## About this app\n'+DESCRIPTION+'\n## '+REVIEW
        row=dict(url=STORE,title=APP+' - Google Play',_text=listing,read_mode='search preview')
        self.assertEqual(exact_listing([row],PKG)['review_ad_evidence'],[])
        class C:
            def fetch(self,*a,**k):return {'results':[dict(url=STORE,title=APP,full_content=listing)]}
            def search(self,*a,**k):return {'results':[]}
            def fetch_articles(self,*a,**k):return {'results':[]}
        with patch('signal_engine.signals',return_value=None):
            r=Desk(C).research(PKG,deep=True,economical=True)
        self.assertEqual(r['recommendation']['angle'],ANGLE)
        self.assertNotIn('swiping',str(r));self.assertEqual(r['identity']['review_ad_evidence'][0]['report_count'],1)
    def test_cross_app_review_mismatch_and_no_ads_cannot_propose_trial(self):
        i=dict(app=APP,publisher=OWNER,source=STORE,store_id=PKG,ads_disclosed=True,review_ad_evidence=review_evidence(REVIEW,OWNER,STORE,date(2027,1,1)))
        self.assertEqual(ranked_suggest(i,[])['angle'],ANGLE)
        i['review_ad_evidence'][0]['source']=OTHER
        self.assertNotEqual(ranked_suggest(i,[])['angle'],ANGLE)
        i['review_ad_evidence'][0]['source']=STORE;i['ads_disclosed']=False
        self.assertNotEqual(ranked_suggest(i,[])['angle'],ANGLE)
    def test_actual_streamlit_entry_stays_short_and_copy_ready(self):
        from streamlit.testing.v1 import AppTest
        from qa_budget import PublicBudget
        i=dict(app=APP,publisher=OWNER,source=STORE,store_id=PKG,ads_disclosed=True,iap_disclosed=False,review_ad_evidence=review_evidence(REVIEW,OWNER,STORE,date(2027,1,1)))
        d=ranked_suggest(i,[]);r=dict(input=PKG,identity=i,recommendation=d,pitch=d['opener'],errors=[],evidence=[],searches=0,elapsed_sec=0)
        with patch.dict(os.environ,{'PUBLISHER_SIGNAL_PUBLIC_QA':'1'}),patch('signal_engine.Desk.research',return_value=r),patch('qa_budget.PUBLIC_BUDGET',PublicBudget(gap=0)):
            at=AppTest.from_file('streamlit_app.py').run(timeout=30)
            next(w for w in at.text_input if w.label.startswith('Android package')).set_value(PKG)
            next(w for w in at.button if w.label=='Research').click().run(timeout=30)
            self.assertFalse(at.exception)
            self.assertIn('audio controls',next(w for w in at.text_area if w.label=='LinkedIn opener (draft only)').value)
            self.assertIn('unwanted audio complaints',next(w for w in at.text_area if w.label=='Detailed draft').value)
