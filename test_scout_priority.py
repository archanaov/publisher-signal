import unittest
from datetime import date,timedelta
from scout_priority import evaluate
from test_scout_auto import card, app_brief
from scout_outreach import audience
from gtm_scout_feed import make_card

class Ranking(unittest.TestCase):
    def test_corroborated_fresh_growth_beats_stale_authorization(self):
        today=date.today()
        stale=card(1)
        stale["publication_date"]=(today-timedelta(days=25)).isoformat()
        chart=card(2,"Observed chart rise")
        hire=make_card("Official dated monetization appointment","Official news",chart["company"],"https://publisher.example/appointment",chart["observed"],person="Example Person",role="Head of Monetization",publication_date=str(today))
        rank=evaluate(chart,[chart,hire])
        self.assertTrue(rank["corroborated"])
        self.assertIn("publisher-level",rank["reason"])
        self.assertGreater(rank["score"],evaluate(stale)["score"])
    def test_duplicate_same_host_and_other_apps_do_not_inflate(self):
        x=card(2,"Observed chart rise")
        another=card(3,company=x["company"])
        same_host=card(2,"New exact app-domain authorization")
        duplicate=dict(x,source="https://different.example/chart")
        self.assertEqual(evaluate(x,[another,same_host,duplicate]),evaluate(x))
    def test_upcoming_hire_not_current_owner(self):
        x=make_card("Official dated monetization appointment","Official news","Example Publisher","https://publisher.example/new",str(date.today()),person="Example Person",role="Head of Monetization",publication_date=str(date.today()),effective_month="2099-01")
        self.assertIn("confirm start date",evaluate(x,bundle="com.sample.app")["reason"])
    def test_future_appointment_not_current_corroboration(self):
        today=date.today()
        x=card(2,"Observed chart rise")
        hire=make_card("Official dated monetization appointment","Official news",x["company"],"https://publisher.example/new",str(today),person="Example Person",role="Head of Monetization",publication_date=str(today),effective_month=(today.replace(day=28)+timedelta(days=4)).isoformat()[:7])
        self.assertEqual(evaluate(x,[hire],today=today),evaluate(x,today=today))
    def test_stale_or_unverified_not_corroboration(self):
        x=card(2,"Observed chart rise")
        y=card(2);y["source"]="https://another.example/app-ads.txt";y["publication_date"]=str(date.today()-timedelta(days=31))
        z=dict(y,publication_date=str(date.today()),seller_source="")
        self.assertEqual(evaluate(x,[y,z]),evaluate(x))
    def test_future_dated_observation_not_recent_growth(self):
        today=date.today();x=card(2,"Observed chart rise")
        future=dict(x,publication_date=str(today+timedelta(days=1)))
        self.assertLess(evaluate(future,today=today)["score"],evaluate(x,today=today)["score"])
        self.assertIn("future-dated",evaluate(future,today=today)["reason"])
    def test_exact_company_and_lifecycle_hold(self):
        x=card(1)
        r=app_brief(x);r["identity"]["publisher"]="Mismatched owner"
        self.assertFalse(audience(r,x)["qualified"])
        r=app_brief(x);r["recommendation"]["hold_outreach"]=True
        self.assertFalse(audience(r,x)["qualified"])
        r=app_brief(x);r["appgoblin"]["status"]="unavailable"
        self.assertFalse(audience(r,x)["qualified"])
