import unittest
from unittest.mock import patch
from public_partner import PartnerPublic
from signal_engine import Desk
from public_google import GooglePublic
from case_actions import action_candidates
from test_round14_partner_hub import IDENTITY as MERGE, HUB as UHUB, CASE as UCASE, HOST as UHOST

PKG="com.kawaii.craft.world"
APP="Kawaii World - Craft and Build"
OWNER="VOPI Team"
STORE="https://play.google.com/store/apps/details?id="+PKG
HOST="https://appodeal.com"
HUB=HOST+"/success-stories/"
CASE=HUB+"5-steps-double-ad-revenues-diversify-ad-networks/"
TITLE="Kawaii World success: diversifying ad networks"
# Fact-preserving paraphrase of primary case, no article text copied.
BODY=("Kawaii World from VOPI Team previously had concentrated ad revenue, with a few networks making up most impressions. "
      "Appodeal integrated additional ad networks specializing in interstitial ads. "
      "The team adjusted market configurations, ad frequency and timing to balance player experience with fill rate. "
      "The combination increased ad revenue and impressions over two months, improving stability and ad ARPU. "
      "The study is historical, and does not establish present buying paths.")
IDENTITY=dict(app=APP,publisher=OWNER,store_id=PKG,source=STORE,ads_disclosed=True,iap_disclosed=True,category="Simulation")

def row(url,title,body):return dict(url=url,title=title,full_content=body,excerpts=[body])

class PartnerRoutingTests(unittest.TestCase):
    def test_hints_prioritize_and_other_hubs_remain_eligible(self):
        calls=[]
        unity="https://unity.com";moloco="https://www.moloco.com"
        uh=unity+"/solutions/app-monetization";mh=moloco+"/customers"
        files={host+"/robots.txt":"User-agent: *\nAllow: /" for host in (unity,moloco,HOST)}
        files.update({uh:"<p>Unrelated hub</p>",mh:"<p>Unrelated hub</p>",HUB:'<a href="'+CASE+'">'+TITLE+'</a>',
                      CASE:"<title>"+TITLE+"</title><main>"+BODY+"</main>"})
        def fetch(url):calls.append(url);return files[url].encode()
        hubs=[(uh,"/resources/","Unity"),(mh,"/case-studies/","Moloco"),(HUB,"/success-stories/","Appodeal")]
        with patch("public_partner.HUBS",hubs):
            found=PartnerPublic(fetch=fetch).cases(IDENTITY,partner_hints=["appodeal"])
        self.assertEqual(calls[:2],[HOST+"/robots.txt",HUB])
        self.assertEqual([x["source"] for x in found],[CASE])
        self.assertIn(uh,calls);self.assertIn(mh,calls)
        self.assertLessEqual(len(calls),10)

    def test_no_hint_hybrid_keeps_unity_priority_after_nonmatching_hubs(self):
        calls=[]
        files={UHOST+"/robots.txt":"User-agent: *\nAllow: /",UHUB:'<a href="'+UCASE+'">Metacore</a>'}
        # Real R14 fixture represents official Unity published case.
        from test_round14_partner_hub import html, TITLE as UTITLE, BODY as UBODY
        files[UCASE]=html(UTITLE,UBODY)
        for host,url in ((HOST,HUB),("https://www.moloco.com","https://www.moloco.com/customers")):
            files[host+"/robots.txt"]="User-agent: *\nAllow: /"
            files[url]="<p>Unrelated hub</p>"
        def fetch(url):calls.append(url);return files[url].encode()
        hubs=[(HUB,"/success-stories/","Appodeal"),("https://www.moloco.com/customers","/case-studies/","Moloco"),(UHUB,"/resources/","Unity")]
        with patch("public_partner.HUBS",hubs):
            found=PartnerPublic(fetch=fetch).cases(MERGE)
        self.assertEqual(calls[:2],[UHOST+"/robots.txt",UHUB])
        self.assertEqual([x["source"] for x in found],[UCASE])
        self.assertIn(HUB,calls)
        self.assertLessEqual(len(calls),10)

    def test_complete_desk_demand_concentration_public_case(self):
        class G(GooglePublic):
            def listing(self,ident):return dict(IDENTITY)
            def cases(self,identity):return []
        class Client:
            def search(self,*args,**kwargs):return {"results":[row(CASE,TITLE,BODY)]}
            def fetch(self,*args,**kwargs):return {"results":[row(STORE,APP+" - Google Play",f"[{OWNER}](https://play.google.com/store/apps/dev?id=5737474007511063932)\nContains ads\nIn-app purchases\nKawaii World is a sandbox simulation.")]}
            def fetch_articles(self,urls,objective):return {"results":[row(CASE,TITLE,BODY) for x in urls if x==CASE]}
        with patch("public_partner.HUBS",[]),patch("signal_engine.signals",return_value=None):
            r=Desk(lambda:Client(),google_factory=lambda:G(fetch=lambda u:b"")).research(PKG,deep=True,economical=True)
        self.assertEqual(r["recommendation"]["angle"],"Historical demand concentration experiment",str(r["recommendation"]))
        self.assertIn(CASE,r["recommendation"]["sources"])
        self.assertIn("frequency",r["recommendation"]["decision"]["validation"])
        self.assertIn("concentration",r["recommendation"]["decision"]["validation"])

    def test_not_invented_for_future_or_unrelated(self):
        case={"source":CASE,"exact_app":True,"monetization":True,"read_mode":"page text"}
        for invalid in (BODY.replace("integrated additional ad networks","plans to integrate additional ad networks"),
                        BODY.replace("concentrated ad revenue","ad revenue").replace("a few networks","several networks"),
                        BODY.replace("Appodeal integrated","Another app used this approach. Appodeal integrated")):
            self.assertNotIn("Historical demand concentration experiment",[x[0] for x in action_candidates(dict(case,_text=invalid),APP)])
