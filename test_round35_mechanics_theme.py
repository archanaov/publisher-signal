import unittest
from signal_engine import store_signals
from pitch import ranked_suggest

class GameMechanics(unittest.TestCase):
    def suggest(self,app,description):
        identity=dict(app=app,publisher="Demo Studio",source="https://play.google.com/store/apps/details?id=demo.game",ads_disclosed=True,**store_signals(description))
        return identity["product_features"],ranked_suggest(identity,[])
    def test_theme_not_mechanic(self):
        f,r=self.suggest("Sweet Escapes","Match-3 puzzle levels to build a bakery, cook desserts and decorate restaurants. Meet customers as you complete puzzles.")
        self.assertTrue(f["level_puzzles"])
        self.assertFalse(f["timed_cooking_game"])
        self.assertFalse(f["cooking_game"])
        self.assertEqual(r["angle"],"Level puzzles: protect puzzle flow")
        self.assertIn("puzzle",r["linkedin_opener"].lower())
        self.assertNotIn("serving",r["linkedin_opener"])
    def test_cooking_actions_and_timing(self):
        f,r=self.suggest("Cooking game","Serve customers before orders expire. Prepare dishes and cook meals in time management levels.")
        self.assertTrue(f["timed_cooking_game"])
        self.assertEqual(r["angle"],"Cooking games: protect timed gameplay")
        f,r=self.suggest("Cooking simulation","Cook meals and serve customers at your restaurant.")
        self.assertFalse(f["timed_cooking_game"])
        self.assertTrue(f["cooking_game"])
        self.assertEqual(r["angle"],"Cooking games: protect serving flow")
