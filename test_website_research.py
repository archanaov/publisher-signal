import unittest
from unittest.mock import patch
from signal_engine import Desk, article_key
from website_research import store_links,navigation,product_facts,match_seed
from signal_engine import store_signals

STORE='https://play.google.com/store/apps/details?id=trail.word'
SITE='https://trailgames.org/wordtrail'
ADS='https://trailgames.org/wordtrail/advertising'
PRIV='https://sharedpolicy.org/trail-word'
STORE_TEXT='[Trail Games](https://play.google.com/store/apps/dev?id=14)\nContains ads\nIn-app purchases\n[Website]('+SITE+')\n[Privacy Policy]('+PRIV+')'
HOME='Wordtrail Adventures by Trail Games. Enjoy free daily word puzzles and a membership with extra challenges. [Advertising]('+ADS+') [Other company](https://evil.org/advertising) [Log in](/account) '
AD_BODY='Wordtrail Adventures is our free puzzle app. Players can watch an ad to get hints and unlock help with difficult words. We also have in-app purchases. '+('Our game includes daily puzzles. '*4)
def result(url,title,body):return {'url':url,'title':title,'full_content':body}
class Client:
    rate_limited=False
    def __init__(self):self.events=[]
    def fetch(self,url,objective):
        self.events.append(('store',url))
        return {'results':[result(STORE,'Wordtrail Adventures - Google Play',STORE_TEXT)]}
    def search(self,objective,queries):
        self.events.append(('search',objective))
        return {'results':[]}
    def fetch_articles(self,urls,objective):
        self.events.append(('pages',list(urls)))
        return {'results':[result(u,'Wordtrail Adventures',HOME if u==SITE else AD_BODY if u==ADS else 'Privacy policy. We may use advertising partners and similar services. '*4) for u in urls]}

class StoreWebsite(unittest.TestCase):
    def test_extract_store_anchors_and_google_wrapper(self):
        x=store_links(STORE_TEXT+'\n[Developer Website](https://www.google.com/url?q=https%3A%2F%2Fdeveloper.org%2Fapp)\n[Website](https://192.168.1.5/secret)\n[Website](https://linkedin.com/company/test)',article_key)
        self.assertIn({'url':SITE,'role':'website'},x)
        self.assertIn({'url':'https://developer.org/app','role':'website'},x)
        self.assertIn({'url':PRIV,'role':'privacy'},x)
        self.assertEqual(len(x),3)
    def test_navigation_is_same_origin_only_and_no_privacy_grant(self):
        row={'url':SITE,'title':'Wordtrail Adventures','_text':HOME}
        self.assertEqual(navigation(row,{'url':SITE,'role':'website'},article_key,'Wordtrail Adventures'),[ADS])
        self.assertEqual(navigation(row,{'url':SITE,'role':'privacy'},article_key,'Wordtrail Adventures'),[])
    def test_same_site_canonical_redirect_only(self):
        root={"url":"https://trailgames.org/","role":"website"}
        self.assertEqual(match_seed("https://www.trailgames.org/en/start",[root],article_key),root)
        self.assertIsNone(match_seed("https://other.org/",[root],article_key))
        self.assertIsNone(match_seed("https://sharedpolicy.org/another",[{"url":PRIV,"role":"privacy"}],article_key))
    def test_privacy_and_different_app_not_monetization_proof(self):
        self.assertIsNone(product_facts({'url':PRIV,'title':'Wordtrail Adventures Privacy Policy','_text':AD_BODY},'Wordtrail Adventures','trail.word',store_signals))
        self.assertIsNone(product_facts({'url':ADS,'title':'Another title','_text':'Another app has ads. '+('text '*25)},'Wordtrail Adventures','trail.word',store_signals))
    @patch('signal_engine.signals',return_value=None)
    def test_store_site_then_navigation_then_external_research(self,_):
        c=Client();x=Desk(lambda:c).research('trail.word',deep=True)
        self.assertEqual(c.events[0][0],'store')
        self.assertEqual(x['website_calls'],2)
        self.assertEqual(x['identity']['placement_source'],ADS)
        self.assertTrue(x['identity']['website_ads_documented'])
        self.assertIn(ADS,x['recommendation']['sources'])
        self.assertIn('hint',x['pitch'].lower())
        self.assertIn(ADS,[r['url'] for r in x['website_checks'] if r['status']=='Read'])
        self.assertFalse(any('evil.org' in str(e) for e in c.events))
        self.assertNotIn(AD_BODY,str(x))
    @patch('signal_engine.signals',return_value=None)
    def test_direct_store_website_current_objective(self,_):
        from datetime import date
        class ObjectiveClient(Client):
            def fetch_articles(self,urls,objective):
                out=super().fetch_articles(urls,objective)
                for row in out["results"]:
                    if row["url"]==ADS:
                        row["full_content"]="Wordtrail Adventures' current priority is protecting subscription conversion while growing ad revenue. "+AD_BODY
                        row["publish_date"]=date.today().isoformat()
                return out
        x=Desk(lambda:ObjectiveClient()).research("trail.word",deep=True)
        self.assertEqual(x["recommendation"]["objective"]["family"],"purchase")
        self.assertIn(ADS,x["recommendation"]["sources"])
        self.assertIn("Current dated exact-app objective",x["recommendation"]["decision"]["evidence_strength"])

    @patch('signal_engine.signals',return_value=None)
    def test_direct_website_no_ad_policy_supersedes_store_disclosure(self,_):
        class PolicyClient(Client):
            def fetch_articles(self,urls,objective):
                out=super().fetch_articles(urls,objective)
                for row in out["results"]:
                    if row["url"]==SITE:
                        row["full_content"]="There are no ads in Wordtrail Adventures. Wordtrail Adventures is an independent nonprofit. Development is supported by grants and donations. "+HOME
                return out
        x=Desk(lambda:PolicyClient()).research("trail.word",deep=True)
        self.assertTrue(x["recommendation"]["hold_outreach"])
        self.assertEqual(x["recommendation"]["hold_reason"],"publisher_policy_no_ads")
        self.assertFalse(x["pitch"])
        self.assertIn(SITE,x["recommendation"]["sources"])

    @patch('signal_engine.signals',return_value=None)
    def test_premium_no_ads_is_specific_qualification_when_free_ads_unverified(self,_):
        from pitch import ranked_suggest
        row={'url':ADS,'title':'Wordtrail Adventures Premium','_text':'Wordtrail Adventures offers a paid subscription with no ads and extra puzzles. '+('Enjoy daily word games. '*5)}
        f=product_facts(row,'Wordtrail Adventures','trail.word',store_signals)
        self.assertTrue(f['ad_free_premium']);self.assertFalse(f['ads'])
        x=ranked_suggest({'app':'Wordtrail Adventures','publisher':'Trail Games','source':STORE,'ads_disclosed':False,'ad_free_premium_source':ADS},[],None)
        self.assertEqual(x['level'],'qualification');self.assertIn('ad-free premium',x['linkedin_opener']);self.assertIn(ADS,x['sources'])
    @patch('signal_engine.signals',return_value=None)
    def test_blocked_site_does_not_stop_external_search(self,_):
        class Block(Client):
            def fetch_articles(self,urls,objective):raise RuntimeError('403')
        c=Block();x=Desk(lambda:c).research('trail.word',deep=True)
        self.assertTrue(x['pitch']);self.assertTrue(any('individual public articles' in str(e) for e in c.events))
        self.assertTrue(all(r['status']=='Unavailable' for r in x['website_checks']))


    @patch('signal_engine.signals',return_value=None)
    def test_rich_exact_store_does_not_repeat_identity_search(self,_):
        class Rich(Client):
            def fetch(self,url,objective):
                self.events.append(('store',url))
                return {'results':[result(STORE,'Wordtrail Adventures - Google Play',STORE_TEXT+'\nEnjoy daily word puzzles, or subscribe for a membership.')]}
        c=Rich();x=Desk(lambda:c).research('trail.word',deep=True)
        self.assertEqual(x['identity']['publisher'],'Trail Games')
        self.assertIn("Exact store read sufficient; duplicate identity search skipped",x['research_lanes'])
        self.assertFalse(any('Find the exact official Google Play' in str(e) for e in c.events))
        self.assertTrue(any('individual public articles' in str(e) for e in c.events))
        self.assertIn(ADS,x['recommendation']['sources'])
