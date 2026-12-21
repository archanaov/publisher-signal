import unittest
from unittest.mock import patch
from signal_engine import Desk, article_key

STORE = "https://play.google.com/store/apps/details?id=studio.wordtrail"
URL = "https://partner-a.org/case-studies/wordtrail"
OTHER = "https://partner-b.org/case-studies/wordtrail"
SELLER = "[Studio Trail](https://play.google.com/store/apps/dev?id=1)"
BODY = ("Studio Trail used in-app bidding to improve ad fill for Wordtrail. "
        "The partners reported an increase in fill rate and ad revenue during the experiment. "
        "More eligible bids helped improve coverage.")

def row(url,title,body):
    return dict(url=url,title=title,excerpts=[body])

class Client:
    def __init__(self, articles):
        self.calls=0
        self.articles=articles
        self.urls=[]
    def search(self, objective, queries):
        self.calls+=1
        if self.calls==1:
            return {"results":[row(STORE,"Wordtrail - Apps on Google Play",SELLER+"\nContains ads")]}
        return {"results":[row(URL,"Wordtrail monetization case study",BODY),
                           row(OTHER,"Wordtrail second monetization case study",BODY)]}
    def fetch_articles(self, urls, objective):
        self.urls=urls
        if isinstance(self.articles,Exception):
            raise self.articles
        return {"results":self.articles}

class ArticleTests(unittest.TestCase):
    @patch("signal_engine.signals",return_value=None)
    def test_verified_sponsorship_drafts_without_store_ad_disclosure(self,_):
        url="https://support.studiotrail.org/articles/sponsorship"
        offer=("Studio Trail helps brands partner with its Wordtrail platform. "
               "Digital advertising opportunities include sponsorship of online tournaments. "
               "Contact our team to discuss a package.")
        class Sponsored(Client):
            def search(self, objective, queries):
                self.calls+=1
                if self.calls==1:
                    return {"results":[row(STORE,"Wordtrail - Apps on Google Play",
                        SELLER+"\nIn-app purchases\n[Website](https://studiotrail.org)")]}
                if any("site:studiotrail.org" in query for query in queries):
                    return {"results":[row(url,"Sponsorship and advertising",offer)]}
                return {"results":[]}
        client=Sponsored([row(url,"Sponsorship and advertising",offer)])
        out=Desk(lambda:client).research("studio.wordtrail")
        self.assertEqual(out["recommendation"]["source"],url)
        self.assertIn("online tournament sponsorships",out["pitch"])
        self.assertFalse(out["identity"]["ads_disclosed"])
        self.assertEqual(out["article_check"]["matched"],1)
        other=Sponsored([row(url,"Sponsorship and advertising",
                    "Studio Trail no longer offers sponsorship of online tournaments. "+offer)])
        out=Desk(lambda:other).research("studio.wordtrail")
        self.assertEqual(out["recommendation"]["level"],"qualification")
        self.assertEqual(out["article_check"]["matched"],0)

    @patch("signal_engine.signals",return_value=None)
    def test_retrieved_content_used_other_url_rejected_and_text_discarded(self,_):
        redirected=row("https://partner-a.org/case-studies/other","Wordtrail fake",BODY)
        right=row(URL,"Wordtrail monetization case study",BODY)
        client=Client([redirected,right])
        out=Desk(lambda:client).research("studio.wordtrail")
        self.assertEqual(out["article_check"],dict(attempted=2,read=1,matched=1))
        self.assertEqual(out["recommendation"]["source"],URL)
        self.assertEqual(out["evidence"][0]["read_mode"],"article extract")
        self.assertIn("auction",out["pitch"].lower())
        self.assertNotIn("_text",str(out))
        self.assertNotIn(BODY,str(out))

    @patch("signal_engine.signals",return_value=None)
    def test_snippet_cannot_write_claim_when_fetch_unavailable(self,_):
        client=Client(RuntimeError("unavailable"))
        out=Desk(lambda:client).research("studio.wordtrail")
        self.assertEqual(out["article_check"]["read"],0)
        self.assertEqual(out["recommendation"]["level"],"qualification")
        self.assertTrue(all(item["context_only"] for item in out["evidence"]))

    @patch("signal_engine.signals",return_value=None)
    def test_wrong_article_body_not_promoted_by_matching_title(self,_):
        wrong=row(URL,"Wordtrail monetization case study","Another Studio gained through user acquisition. "*5)
        out=Desk(lambda:Client([wrong])).research("studio.wordtrail")
        self.assertEqual(out["article_check"]["read"],1)
        self.assertEqual(out["article_check"]["matched"],0)
        self.assertEqual(out["recommendation"]["level"],"qualification")

    @patch("signal_engine.signals",return_value=None)
    def test_general_marketing_story_not_mistaken_for_acquisition_experiment(self,_):
        general=row(URL,"Wordtrail success story",
                    "Wordtrail is a game from Studio Trail. Visitors can see the app installs total. "
                    "This article describes store screenshots, social presence and game design. ")
        out=Desk(lambda:Client([general])).research("studio.wordtrail")
        self.assertEqual(out["article_check"]["read"],1)
        self.assertEqual(out["article_check"]["matched"],0)
        self.assertEqual(out["recommendation"]["level"],"qualification")

    def test_public_article_guards(self):
        for url in ("https://127.0.0.1/a","https://service.internal/post",
                    "https://linkedin.com/posts/author","https://user@partner.org/story",
                    "https://partner.org:8000/story","http://partner.org/story"):
            self.assertIsNone(article_key(url),url)
        self.assertEqual(article_key("https://www.partner.org/story/#section"),"https://partner.org/story")

