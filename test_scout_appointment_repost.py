"""Offline announcement continuity: don't mistake a new article URL for a new hire."""
import os,tempfile,time,unittest
from datetime import date,timedelta
from hashlib import pbkdf2_hmac
from unittest.mock import patch
import gtm_scout_feed as feed
import gtm_scout_core as core
import scout_shared as shared
from gtm_scout_tab import validate_state
from test_gtm_scout_feed import Net
from test_scout_shared import Fixture
from test_scout_appads import registered
from test_scout_auto import app_brief

PUB="Fixture Publisher"
HOST="publisher.example.org"
URL="https://"+HOST+"/news"

class AppointmentRepost(unittest.TestCase):
    def setUp(self):
        self.c=core.db(":memory:");self.addCleanup(self.c.close);feed.init(self.c)
        self.today=date.fromisoformat(core.now()[:10])
        self.now=time.time()
    def check(self,days,posts):
        links=["https://"+HOST+"/"+slug for slug,person,role,day in posts]
        rss="<rss><channel>"+ "".join(
            f"<item><title>{PUB} hires {person}</title><link>{link}</link><pubDate>{day}T00:00:00Z</pubDate></item>"
            for link,(_,person,role,day) in zip(links,posts))+"</channel></rss>"
        net=Net({URL:rss,**{link:f"<article>{PUB} hired {person} as {role}.</article>" for link,(_,person,role,day) in zip(links,posts)}})
        self.assertEqual(feed.check_news(self.c,net,{"company":PUB,"url":URL,"approved":True},self.now+days*feed.DAY),"checked")
    def test_repost_does_not_refresh_date_or_create_new_card(self):
        old=(self.today-timedelta(days=28)).isoformat()
        self.check(-28,[("original","Jane Smith","AdOps Manager",old)])
        original=feed.cards(self.c)[0]
        self.check(-1,[("repost","Jane Smith","Ad Operations Manager",(self.today-timedelta(days=1)).isoformat())])
        self.assertEqual(feed.cards(self.c),[original])
        self.assertFalse(feed.fresh_signal(original,self.today+timedelta(days=3)))
        for k,v in shared.snapshot(self.c).items():validate_state(k,v)
        # A distinct person or role still counts; separate host and owner
        # stay separate, even if a same-name person appears.
        self.check(1,[("promotion","Jane Smith","Head of AdOps",self.today.isoformat()),
                      ("different-hire","Alex Smith","AdOps Manager",self.today.isoformat())])
        self.assertEqual(len(feed.cards(self.c)),3)
        feed.append_cards(self.c,[dict(original,company="Another Publisher",source="https://other.example.org/jane",event=self.today.isoformat())])
        self.assertEqual(len(feed.cards(self.c)),4)
    def test_authenticated_run_today_does_not_research_expired_repost(self):
        _,ident=registered(self.c,1,HOST,PUB)
        old=(self.today-timedelta(days=30)).isoformat()
        # First observation is historical. New URL has today's date but no
        # explicit new appointment evidence.
        self.check(-30,[("first","Jane Smith","AdOps Manager",old)])
        original=feed.cards(self.c)[0]
        self.check(-1,[("repost","Jane Smith","Ad Operations Manager",(self.today-timedelta(days=1)).isoformat())])
        self.assertEqual(feed.cards(self.c),[original])
        # The same true prospective source and new contact remain usable.
        self.check(0,[("new","Taylor Example","AdOps Manager",self.today.isoformat())])
        self.assertEqual(len(feed.cards(self.c)),2)
        fixture=Fixture();fixture.state["scout_state"].update(shared.snapshot(self.c))
        rpc=shared.RPC("https://abcdefghijklmnopqrst.supabase.co","fixture-key",fixture.transport)
        salt=b"0"*16;token=salt.hex()+":"+pbkdf2_hmac("sha256",b"fixture",salt,600000).hex()
        fresh=feed.cards(self.c)[-1]
        resolved=dict(fresh,bundle=ident,app="Fixture App",store="https://play.google.com/store/apps/details?id="+ident)
        from streamlit.testing.v1 import AppTest
        # Expire original on the next day while retaining fresh announcement.
        actual_fresh=feed.fresh_signal
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{"PUBLISHER_SIGNAL_DB":tmp+"/book.sqlite","SCOUT_AUTO_LIMIT":"2"}),patch("scout_shared.configuration",return_value=rpc),patch("scout_shared.run",return_value={"status":"completed","result":{}}),patch("scout_auto.free_ready",return_value=True),patch.object(core.Net,"raw",side_effect=AssertionError("No network")),patch("scout_auto.default_research",return_value=app_brief(resolved,9000)) as research,patch.object(feed,"fresh_signal",side_effect=lambda x,today=None:actual_fresh(x,self.today+timedelta(days=1))):
            at=AppTest.from_file("streamlit_app.py");at.secrets["PUBLISHER_SIGNAL_ACCESS"]=token
            at.run(timeout=30);at.sidebar.text_input[0].set_value("fixture");at.sidebar.button[0].click().run(timeout=30)
            self.assertFalse(at.exception)
            at.button(key="scout_run_today").click().run(timeout=30)
            self.assertFalse(at.exception)
            self.assertEqual([call.args[0] for call in research.call_args_list],[ident])
            self.assertTrue(any("1 qualified, draft-ready" in w.value for w in at.caption))
            self.assertEqual(sum(x.label=="Email draft" for x in at.text_area),1)
        self.assertFalse(fixture.budget)
