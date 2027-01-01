import unittest
from unittest.mock import patch
from signal_engine import Desk
from public_google import GooglePublic
from public_partner import PartnerPublic

HOST="https://unity.com"
HUB=HOST+"/solutions/app-monetization"
CASE=HOST+"/resources/metacore"
PKG="com.everywear.game5"
STORE="https://play.google.com/store/apps/details?id="+PKG
BALANCY="https://balancy.co/blog/merge-mansion-liveops"
APP="Merge Mansion: Puzzles & Story"
OWNER="Metacore Games Oy"
TITLE="How Metacore increased IAP and ARPDAU"
# Fact-preserving paraphrase of primary Unity case 18 Mar 2025,
# https://unity.com/resources/metacore, not a live fetch.
BODY=("Metacore Games makes Merge Mansion, previously focused on in-app purchases. "
      "The studio explored ad monetization and wanted to retain payer experience. "
      "Metacore tested 6 recommended rewarded ad placements for D30+ non-payers in two countries. "
      "The team established segmentation, cooldown and capping. They measured engagement and ad revenue. "
      "Metacore rolled out six placements to non-payers worldwide. The test increased IAP and ARPDAU in non-paying players. "
      "Their goal was protecting retention and the game's economy.")
IDENTITY=dict(app=APP,publisher=OWNER,store_id=PKG,source=STORE,ads_disclosed=True,iap_disclosed=True)
def html(title,body):return "<title>"+title+"</title><main><p>Mar 18, 2025</p><p>"+body+"</p></main>"
def row(url,title,body):return dict(url=url,title=title,full_content=body,excerpts=[body])
class PartnerHubTests(unittest.TestCase):
    def run_hub(self,title=TITLE,body=BODY,links=None,robots="User-agent: *\nAllow: /"):
        calls=[]
        files={HOST+"/robots.txt":robots,HUB:links or '<a href="/resources/metacore">Learn more</a>',CASE:html(title,body)}
        def fetch(url):
            calls.append(url)
            return files[url].encode()
        return PartnerPublic(fetch=fetch),calls
    def test_exact_publisher_stem_lead_then_article(self):
        partner,calls=self.run_hub()
        with patch("public_partner.HUBS",[(HUB,"/resources/","Unity")]):
            rows=partner.cases(IDENTITY)
        self.assertEqual([x["source"] for x in rows],[CASE])
        self.assertEqual(rows[0]["date"],"2025-03-18")
        self.assertTrue(rows[0]["exact_app"])
        self.assertEqual(calls,[HOST+"/robots.txt",HUB,HOST+"/robots.txt",CASE])
    def test_hub_never_supports_claim_or_cross_host_scope(self):
        for title,body in [(TITLE,BODY.replace("Merge Mansion","Different App")),
                           (TITLE,BODY.replace("Metacore Games","Different Studio")),
                           ("Case studies and success stories of Metacore",BODY)]:
            with self.subTest(title=title,body=body):
                partner,_=self.run_hub(title,body)
                with patch("public_partner.HUBS",[(HUB,"/resources/","Unity")]):
                    self.assertFalse(partner.cases(IDENTITY))
        partner,calls=self.run_hub(links='<a href="https://elsewhere.example/resources/metacore">Metacore</a><a href="/resources/category/metacore">Metacore</a><a href="/resources/unrelated">Another company</a>')
        with patch("public_partner.HUBS",[(HUB,"/resources/","Unity")]):
            self.assertFalse(partner.cases(IDENTITY))
        self.assertEqual(calls,[HOST+"/robots.txt",HUB])
    def test_complete_desk_selects_newer_exact_ad_case_over_older_iap(self):
        partner,calls=self.run_hub()
        class G(GooglePublic):
            def listing(self,ident):return dict(IDENTITY)
            def cases(self,identity):return []
        # The external search lane can see only the historical, purchase-side
        # LiveOps case, as in the live miss. The independent lane reads Unity.
        older=("Merge Mansion implemented LiveOps to segment users by paying status and personalize offers. "
              "They ran an event for non-paying users and personalized offers for paying users. "
              "Purchase revenue and retention improved. ")*3
        listing=f"[{OWNER}](https://play.google.com/store/apps/dev?id=1234)\nContains ads\nIn-app purchases\nMerge Mansion is a puzzle game."
        class Client:
            def search(self,objective,queries):return {"results":[row(BALANCY,"LiveOps in Merge Mansion",older)]}
            def fetch(self,*args,**kwargs):return {"results":[row(STORE,APP+" - Google Play",listing)]}
            def fetch_articles(self,urls,objective):return {"results":[row(BALANCY,"LiveOps in Merge Mansion",older) for x in urls if x==BALANCY]}
        with patch("public_partner.HUBS",[(HUB,"/resources/","Unity")]),patch("signal_engine.PartnerPublic",return_value=partner),patch("signal_engine.signals",return_value=None):
            r=Desk(lambda:Client(),google_factory=lambda:G(fetch=lambda u:b"")).research(PKG,deep=True,economical=True)
        self.assertIn(CASE,calls)
        self.assertIn(CASE,r["recommendation"]["sources"])
        self.assertEqual(r["recommendation"]["angle"],"Historical segmented rewarded rollout",str(r["recommendation"]))
        self.assertIn("cooldown",r["recommendation"]["decision"]["validation"])
