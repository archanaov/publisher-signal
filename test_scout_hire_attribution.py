"""Named hires are distinct from job posts, third-party team and old announcements."""
import os,tempfile,time,unittest
from datetime import date,timedelta
from hashlib import pbkdf2_hmac
from unittest.mock import patch
import gtm_scout_feed as feed
import gtm_scout_core as core
import scout_shared as shared
import scout_priority
from test_gtm_scout_feed import Net
from test_scout_shared import Fixture
from test_scout_appads import registered
from test_scout_auto import app_brief

PUB="Fixture Publisher"
HOST="publisher.example.org"
TITLE=PUB+" hires Jane Smith"
class HireAttribution(unittest.TestCase):
    def test_actual_recent_hire_and_old_or_buyer_side_rejected(self):
        check=lambda body:feed.appointment_details(body,TITLE,PUB,"2027-01-01","2027-01-01")
        valid=PUB+" hired Jane Smith as AdOps Manager on December 20, 2026."
        self.assertEqual(check(valid),("Jane Smith","AdOps Manager","2026-12-20"))
        for body in (
            PUB+" hired Jane Smith as AdOps Manager on November 20, 2026.",
            PUB+" hired Jane Smith as AdOps Manager last year.",
            PUB+" hired Jane Smith as Director of Programmatic Buying.",
            PUB+" hired Jane Smith as Head of Programmatic Advertising for user acquisition.",
            PUB+" seeks AdOps Managers. Jane Smith will interview candidates.",
            "Another Company hired Jane Smith as AdOps Manager. "+PUB+" announced growth.",
            "If "+PUB+" hired Jane Smith as AdOps Manager, revenue might increase.",
            PUB+" hired Jane Smith as AdOps Manager on January 20, 2027.",
        ):
            self.assertIsNone(check(body),body)
        x={"kind":"Official dated monetization appointment","publication_date":"2027-01-01","signal_event_date":"2026-12-20"}
        self.assertEqual(scout_priority.age(x,date(2027,1,1)),12)
        self.assertTrue(feed.fresh_signal(x,date(2027,1,19)))
        self.assertFalse(feed.fresh_signal(x,date(2027,1,20)))
    def test_authenticated_run_today_qualified_publisher_hire_only(self):
        from streamlit.testing.v1 import AppTest
        c=core.db(":memory:");self.addCleanup(c.close);feed.init(c)
        _,ident=registered(c,1,HOST,PUB)
        now=time.time();today=core.now()[:10];url="https://"+HOST+"/news"
        stale=(date.fromisoformat(today)-timedelta(days=40)).isoformat()
        recent=(date.fromisoformat(today)-timedelta(days=6)).isoformat()
        links=["https://"+HOST+"/announcement/"+str(i) for i in range(3)]
        entries=[(PUB+" hires Jane Smith",PUB+" hired Jane Smith as Head of AdOps on "+stale+"."),
                 (PUB+" hires Alex Smith",PUB+" hired Alex Smith as Head of Programmatic Buying."),
                 (PUB+" hires Taylor Example",PUB+" hired Taylor Example as AdOps Manager on "+recent+".")]
        rss="<rss><channel>"+"".join(f"<item><title>{title}</title><link>{link}</link><pubDate>{today}T00:00:00Z</pubDate></item>" for (title,body),link in zip(entries,links))+"</channel></rss>"
        net=Net({url:rss,**{link:"<article>"+body+"</article>" for (_,body),link in zip(entries,links)}})
        self.assertEqual(feed.check_news(c,net,{"company":PUB,"url":url,"approved":True},now),"checked")
        cards=feed.cards(c);self.assertEqual(len(cards),1);x=cards[0]
        self.assertEqual(x["source"],links[2]);self.assertFalse(x["bundle"])
        self.assertEqual(x["person"],"Taylor Example");self.assertEqual(x["signal_event_date"],recent)
        f=Fixture();f.state["scout_state"].update(shared.snapshot(c))
        rpc=shared.RPC("https://abcdefghijklmnopqrst.supabase.co","fixture-key",f.transport)
        salt=b"0"*16;token=salt.hex()+":"+pbkdf2_hmac("sha256",b"fixture",salt,600000).hex()
        resolved=dict(x,bundle=ident,app="Fixture App",store="https://play.google.com/store/apps/details?id="+ident)
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{"PUBLISHER_SIGNAL_DB":tmp+"/book.sqlite","SCOUT_AUTO_LIMIT":"2"}),patch("scout_shared.configuration",return_value=rpc),patch("scout_shared.run",return_value={"status":"completed","result":{}}),patch("scout_auto.free_ready",return_value=True),patch.object(core.Net,"raw",side_effect=AssertionError("No network")),patch("scout_auto.default_research",return_value=app_brief(resolved,9000)) as research:
            at=AppTest.from_file("streamlit_app.py");at.secrets["PUBLISHER_SIGNAL_ACCESS"]=token
            at.run(timeout=30);at.sidebar.text_input[0].set_value("fixture");at.sidebar.button[0].click().run(timeout=30)
            self.assertFalse(at.exception)
            at.button(key="scout_run_today").click().run(timeout=30)
            self.assertFalse(at.exception)
            self.assertEqual([call.args[0] for call in research.call_args_list],[ident])
            self.assertTrue(any("1 qualified, draft-ready" in w.value for w in at.caption))
            self.assertEqual(sum(x.label=="Email draft" for x in at.text_area),1)
        self.assertFalse(f.budget)
