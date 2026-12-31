import unittest
from datetime import date,timedelta
from pitch import ranked_suggest
from opportunity_reasoning import publisher_no_ads_policy
from scout_outreach import audience,draft_plan

class Policy(unittest.TestCase):
    def setUp(self):
        self.i={"app":"ClearTalk Private Messenger","publisher":"Example Foundation","source":"https://play.google.com/store/apps/details?id=org.cleartalk",
                "website_links":[{"role":"website","url":"https://example.org/"}],"ads_disclosed":True}
        self.row={"source":"https://example.org/","date":"","read_mode":"page text","exact_app":True,"first_party":True,"context_only":False,
                  "monetization":False,"acquisition":False,"_text":"There are no ads, no affiliate marketers and no tracking in ClearTalk. ClearTalk is an independent nonprofit. Its development is supported by grants and donations."}
        self.ag={"source":"https://appgoblin.info/apps/org.cleartalk","summaries":{"summary":{"market_status":"PUBLISHED","metrics":{"Estimated monthly active users":999999,"Estimated monthly ad revenue (USD)":10000}},
                 "sdk_scan":{"detections":{"Mediation":["admob.com"]},"ad_vendor_count":8}}}
    def test_nonprofit_policy_overrides_scale_and_old_case(self):
        historical=dict(self.row,_text="ClearTalk Private Messenger added rewarded video ads to improve ad revenue.",date="2024-01-01",source="https://example.org/old",monetization=True)
        out=ranked_suggest(self.i,[historical,self.row],self.ag)
        self.assertTrue(out["hold_outreach"])
        self.assertEqual(out["hold_reason"],"publisher_policy_no_ads")
        self.assertEqual(out["opener"],"")
        self.assertEqual(out["linkedin_opener"],"")
        r={"identity":self.i,"recommendation":out,"appgoblin":self.ag}
        card={"bundle":"org.cleartalk","company":"Example Foundation"}
        q=audience(r,card)
        self.assertFalse(q["qualified"])
        self.assertIn("against advertising",q["status"])
        self.assertFalse(draft_plan(r,card,{"qualified":True,"status":"Qualified via publisher-confirmed DAU"})["draft_ready"])
    def test_not_enough_to_have_no_ads(self):
        for txt in ("ClearTalk has no ads.", "ClearTalk is a nonprofit.", "ClearTalk Private Messenger has no advertising options described here. The developer is a nonprofit.", "ClearTalk has no ads for paid subscribers. It is a nonprofit."):
            self.assertIsNone(publisher_no_ads_policy(dict(self.row,_text=txt),self.i),txt)
    def test_evergreen_policy_separated_by_markdown_and_blank_lines(self):
        body="## No ads. No trackers.\n\nThere are no ads or trackers in ClearTalk. Enjoy your calls.\n\n## Free for everyone\n\nClearTalk is an independent nonprofit. Development is supported by donations."
        self.assertIsNotNone(publisher_no_ads_policy(dict(self.row,_text=body),self.i))
        self.assertIsNone(publisher_no_ads_policy(dict(self.row,_text=body.replace('in ClearTalk','in another app')),self.i))
    def test_explicit_policy_no_other_funding_needed(self):
        self.assertIsNotNone(publisher_no_ads_policy(dict(self.row,_text="ClearTalk will never show ads."),self.i))
    def test_untrusted_stale_and_preview(self):
        for opts in ({"source":"https://example.org.evil.com/"},{"source":"https://thirdparty.org/"},{"source":"https://example.org/archive/2020/foo"},{"date":(date.today()-timedelta(days=366)).isoformat()},{"read_mode":"search preview"},{"context_only":True},{"cached_historical_case":True}):
            self.assertIsNone(publisher_no_ads_policy(dict(self.row,**opts),self.i),opts)
    def test_historical_or_different_scope(self):
        for txt in ("Previously ClearTalk had no ads and was a nonprofit.","ClearTalk has no ads on its premium paid plan. ClearTalk has an independent nonprofit.","Different Messenger has no ads. It is an independent nonprofit.","ClearTalk's founder denies the claim that there are no ads in ClearTalk. It is a nonprofit.","ClearTalk may offer no ads for a trial. It is supported by donations.","ClearTalk has no ads in private chats. It is supported by donations.","No ads in ClearTalk? ClearTalk is a nonprofit."):
            self.assertIsNone(publisher_no_ads_policy(dict(self.row,_text=txt),self.i),txt)

if __name__=="__main__":unittest.main()
