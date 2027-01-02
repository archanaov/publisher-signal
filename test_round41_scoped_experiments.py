import os,unittest
from unittest.mock import patch
from case_actions import action_candidates,scoped_experiment
from pitch import strategic_case_hooks,specific_case_hook,ranked_suggest
from qa_budget import PublicBudget

APP="Example Board Arena"
URL="https://admob.google.com/home/resources/example-board"
STORE="https://play.google.com/store/apps/details?id=com.example.board"
ANGLE="Historical offline interstitial purchase protection"
SECOND="Historical registration incentive economics"
BODY=(f"{APP} uses in-app purchases and rewarded videos. "
      "The studio increased ads and offered an IAP to remove ads, hurting experience. "
      "Then they tried offering an ad-free match after a rewarded ad, but ad revenue decreased. "
      "Smart segmentation showed ads only to predicted non-spenders. "
      "They created one interstitial ad unit and chose to place the new unit in offline mode against a bot. "
      "Live multiplayer was unchanged. The rollout reached 60% of players. "
      "Interstitial ad revenue increased by 38% and overall revenue grew 23%. "
      "Retention and ARPPU remained steady. They expect further growth after rollout.")
MIX=(f"The studio portfolio includes {APP}. The team compared bidding and waterfall mediation across its portfolio. "
     "Bidding increased overall portfolio ad revenue by 300%. "
     f"For {APP}, the team tested registration coin incentives of 35, 100 and 200 coins. "
     "200 coins performed best for retention, IAP and IAA. "
     "In three other games they tested rewarded advertising and increased ad revenue by 40%.")
IDENT=dict(app=APP,publisher="Example Studio",source=STORE,store_id="com.example.board",ads_disclosed=True,iap_disclosed=True,category="Board")
def case(body,**over):
    return dict(source=URL,title="Example Studio ad strategies",_text=body,scope=APP,exact_app=True,partner_case=True,monetization=True,acquisition=False,read_mode="page text",date="2024-01-01")|over

class ScopedTests(unittest.TestCase):
    def test_success_versus_failed(self):
        c=case(BODY)
        self.assertEqual(scoped_experiment(c,APP),ANGLE)
        self.assertEqual([x[0] for x in action_candidates(c,APP)],[ANGLE])
        self.assertIsNone(specific_case_hook(c,APP))
        for v in (BODY.replace("against a bot","in live matches"),BODY.replace("predicted non-spenders","all players"),BODY.replace("revenue increased","revenue decreased"),BODY.replace("remained steady","fell")):
            self.assertNotEqual(scoped_experiment(case(v),APP),ANGLE)
        self.assertIsNone(scoped_experiment(case(BODY,exact_app=False),APP))
    def test_named_registration_sibling(self):
        c=case(MIX)
        self.assertEqual([x[0] for x in strategic_case_hooks(c,APP,IDENT)],[SECOND])
        self.assertIsNone(specific_case_hook(c,APP))
        self.assertIsNone(scoped_experiment(case(MIX.replace(f"For {APP}","For another game")),APP))
        self.assertIsNone(scoped_experiment(case(MIX.replace("performed best","might perform best")),APP))
    def test_rank_and_ui(self):
        from signal_engine import Desk
        from streamlit.testing.v1 import AppTest
        import test_round31_controlled_nonpayer as fixture
        with patch.object(fixture,"APP",APP),patch.object(fixture,"BODY",BODY),patch.object(fixture,"IDENT",IDENT),patch.object(fixture,"URL",URL),patch.object(fixture,"PKG",IDENT["store_id"]),patch.object(fixture,"STORE",STORE),patch.object(fixture,"TITLE","Example Studio monetizes Example Board Arena with smart segmentation"):
            r=fixture.research()
        p=r["recommendation"]
        self.assertEqual(p["angle"],ANGLE,p)
        self.assertIn("offline",p["linkedin_opener"])
        self.assertNotIn("38%",p["linkedin_opener"])
        self.assertIn("predicted",p["decision"]["validation"])
        with patch.dict(os.environ,{"PUBLISHER_SIGNAL_PUBLIC_QA":"1"}),patch.object(Desk,"research",return_value=r),patch("qa_budget.PUBLIC_BUDGET",PublicBudget(gap=0)):
            at=AppTest.from_file("streamlit_app.py").run(timeout=30)
            next(w for w in at.text_input if w.label.startswith("Android package")).set_value(IDENT["store_id"])
            next(w for w in at.button if w.label=="Research").click().run(timeout=30)
            self.assertFalse(at.exception)
            opener=next(w for w in at.text_area if w.label=="LinkedIn opener (draft only)").value
            self.assertIn("offline",opener)
            self.assertLessEqual(len(opener),300)

class StoreCategoryAndAlias(unittest.TestCase):
    def test_game_not_photo(self):
        from signal_engine import store_signals
        listing="About this game\nAn RPG where players battle monsters in dungeons. Edit photos in the gallery. Solve puzzles and progress levels."
        flags=store_signals(listing)["product_features"]
        self.assertTrue(flags["gameplay_identity"])
        self.assertTrue(flags["photo_tools"])
        for identity in (dict(IDENT,product_features=flags),dict(IDENT,category="Role Playing",product_features={"photo_tools":True,"level_puzzles":True})):
            result=ranked_suggest(identity,[])
            self.assertNotIn("photo",result["linkedin_opener"].lower())
        clean=ranked_suggest(dict(IDENT,category="Photography",product_features={"photo_tools":True}),[])
        self.assertIn("photo",clean["angle"].lower())
    def test_exact_board_descriptor(self):
        from signal_engine import partner_named_app_case
        from pitch import outreach_app_name
        app=APP+"- Board Game"
        named=f"Example Studio publishes {APP}, a popular strategy board game. "+BODY
        ident=dict(IDENT,app=app)
        self.assertTrue(partner_named_app_case(ident,"Example Studio improves ad revenue",named))
        self.assertFalse(partner_named_app_case(dict(ident,app=APP+"- Board Game 2"),"Example Studio improves ad revenue",named))
        self.assertFalse(partner_named_app_case(ident,"Example Studio improves ad revenue",named.replace("strategy board game","popular app")))
        self.assertEqual(outreach_app_name(ident),APP)
        self.assertEqual(scoped_experiment(case(named),app),ANGLE)
