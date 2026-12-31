import unittest
from signal_engine import exact_listing,store_signals
from store_disclosure import store_badges

class StoreDisclosureScope(unittest.TestCase):
    def identity(self,body,title="Example App - Apps on Google Play"):
        row={"url":"https://play.google.com/store/apps/details?id=demo.reader","title":title,
             "_text":"[Example Publisher](https://play.google.com/store/apps/dev?id=123)\n"+body}
        return exact_listing([row],"demo.reader")
    def test_localized_positive_badges(self):
        for badges in ("Contains ads In-app purchases", "Contient des annonces Achats via l'appli",
                       "Contiene anuncios Compras en la aplicación","Berisi iklan Pembelian dalam aplikasi"):
            with self.subTest(badges=badges):
                i=self.identity(badges)
                self.assertTrue(i["ads_disclosed"]);self.assertTrue(i["iap_disclosed"])
    def test_related_app_reviews_not_borrowed(self):
        for title in ("Similar apps","Ratings and reviews","More by","Aplikasi serupa","Applications similaires","Calificaciones y opiniones"):
            with self.subTest(title=title):
                i=self.identity("## About this app\nA reading tool.\n## "+title+"\nContains ads In-app purchases\nWatch an ad to get a hint.")
                self.assertFalse(i["ads_disclosed"]);self.assertFalse(i["iap_disclosed"]);self.assertFalse(i["placement_evidence"])
    def test_negated_prose_not_disclosure(self):
        for body in ("This app never contains ads. No in-app purchases.",
                     "Does not contain ads. In-app purchases are unavailable.",
                     "Other apps contain ads. No in-app purchases.",
                     "This app does not contain ads.\n## About this app\nA reading tool."):
            with self.subTest(body=body): self.assertFalse(store_badges(body)["ads_disclosed"])
        self.assertFalse(self.identity("No in-app purchases.")["iap_disclosed"])
    def test_actual_main_placement_preserved(self):
        i=self.identity("Contains ads\n## About this app\nWatch an ad to get a hint.\n## Similar apps\nWatch an ad for coins")
        self.assertEqual(i["placement_evidence"],["watch an ad for a hint"])
    def test_description_ad_mention_not_header_badge(self):
        i=self.identity("## About this app\nOur guide compares products that contain ads.")
        self.assertFalse(i["ads_disclosed"])
if __name__=="__main__":unittest.main()
