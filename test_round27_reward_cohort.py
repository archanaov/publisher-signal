"""Independent exact-app public case replays; historical figures not copied into drafts."""
import os,unittest
from unittest.mock import patch
from public_google import GooglePublic
from signal_engine import Desk
from case_actions import action_candidates

OBS="Historical opt-in cohort comparison"
NET="https://admob.google.com/home/resources/hardcore-gaming-publisher-netmarble-triples-user-retention-with-admob-rewarded-video-ads/"
N_BODY=("Netmarble integrated rewarded video ads into Seven Deadly Sins alongside IAP in 2019. "
        "For Seven Deadly Sins they adjusted initial item collection placements following user feedback and tracked purchase conversion. "
        "Users who opted in to watching rewarded ads had three times higher retention than users who did not opt in. "
        "The provider's eCPM exceeded the game average and its impressions accounted for 42% of all rewarded ad impressions.")
def research():
    pkg,name,owner,url,body,category=("com.netmarble.nanagb","The Seven Deadly Sins","Netmarble",NET,N_BODY,"Role Playing")
    store="https://play.google.com/store/apps/details?id="+pkg
    title="Netmarble triples user retention with rewarded video ads"
    body = f"Netmarble launched titles including [Other RPG](https://play.google.com/store/apps/details?id=com.example.other) and [Seven Deadly Sins]({store}). " + body
    identity=dict(app=name,publisher=owner,store_id=pkg,source=store,ads_disclosed=True,iap_disclosed=True,category=category)
    def row(u,t,b):return dict(url=u,title=t,full_content=b,excerpts=[b])
    class G(GooglePublic):
        def listing(self,ident):return dict(identity)
        def cases(self,ident):return []
    class Client:
        def search(self,*a,**kw):return {"results":[row(url,title,body)]}
        def fetch(self,*a,**kw):return {"results":[row(store,name+" - Google Play",owner+"\nContains ads\nIn-app purchases\nApp listing.")]}
        def fetch_articles(self,urls,objective):return {"results":[row(url,title,body) for u in urls if u==url]}
    with patch("public_partner.HUBS",[]),patch("signal_engine.signals",return_value=None):
        return Desk(lambda:Client(),google_factory=lambda:G(fetch=lambda u:b"")).research(pkg,deep=True,economical=True)

class RewardCohort(unittest.TestCase):
    def test_collector_selection_bias(self):
        r=research()
        rec=r["recommendation"]
        self.assertEqual(rec["angle"],OBS,rec)
        self.assertIn("selection bias",rec["why"])
        self.assertIn("share, not incremental growth",rec["why"])
        self.assertIn("before they choose",rec["decision"]["validation"])
        self.assertNotIn("42%",rec["linkedin_opener"])
        self.assertNotIn("gacha",rec["linkedin_opener"])
    def test_scope_and_experiment_guards(self):
        c=dict(source=NET,exact_app=True,monetization=True,partner_case=True,read_mode="page text")
        angles=lambda t,**kw:[x[0] for x in action_candidates(dict(c,_text=t)|kw,"The Seven Deadly Sins")]
        self.assertIn(OBS,angles(N_BODY))
        self.assertNotIn(OBS,angles(N_BODY.replace("than users who did not opt in","than baseline")))
        self.assertNotIn(OBS,angles(N_BODY.replace("integrated","plans to integrate")))
        self.assertNotIn(OBS,angles(N_BODY,outcome_only_scope=True))
        self.assertNotIn(OBS,angles(N_BODY,context_only=True))
        self.assertNotIn(OBS,angles(N_BODY,partner_case=False))
        self.assertNotIn(OBS,angles(N_BODY.replace("For Seven Deadly Sins they adjusted","For their unrelated title they adjusted")))
        from signal_engine import partner_named_app_case
        identity=dict(app="The Seven Deadly Sins",publisher="Netmarble")
        prefix="Netmarble launched [Seven Deadly Sins](https://play.google.com/store/apps/details?id=com.netmarble.nanagb). "
        self.assertTrue(partner_named_app_case(identity,"Netmarble rewards case",prefix+N_BODY,"com.netmarble.nanagb"))
        self.assertFalse(partner_named_app_case(identity,"Netmarble rewards case",prefix.replace("com.netmarble.nanagb","com.netmarble.sibling")+N_BODY,"com.netmarble.nanagb"))

        self.assertNotIn(OBS,angles(N_BODY.replace("who did not opt in","in a randomly assigned control arm")))
    def test_actual_streamlit(self):
        from streamlit.testing.v1 import AppTest
        from qa_budget import PublicBudget
        r=research()
        with patch.dict(os.environ,{"PUBLISHER_SIGNAL_PUBLIC_QA":"1"}),patch("signal_engine.Desk.research",return_value=r),patch("qa_budget.PUBLIC_BUDGET",PublicBudget(gap=0)):
            at=AppTest.from_file("streamlit_app.py").run(timeout=30)
            next(w for w in at.text_input if w.label.startswith("Android package")).set_value(r["identity"]["store_id"])
            next(w for w in at.button if w.label=="Research").click().run(timeout=30)
            self.assertFalse(at.exception)
            opener=next(w for w in at.text_area if w.label=="LinkedIn opener (draft only)").value
            self.assertIn("reward",opener)
            self.assertNotIn("42%",opener)
