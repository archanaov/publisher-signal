"""Commercial news needs an actual publisher-led ad event, not a mention."""
from datetime import date
from hashlib import pbkdf2_hmac
import os,tempfile,time,unittest
from unittest.mock import patch
import gtm_scout_core as core
import gtm_scout_feed as feed
import scout_shared as shared
import gtm_scout_tab as tab
from test_gtm_scout_feed import Net
from test_scout_shared import Fixture
from test_scout_appads import registered
from test_scout_auto import app_brief

PUB="Fixture Publisher"
HOST="publisher.example.org"
DAY="2027-01-01"

class CommercialNews(unittest.TestCase):
    def test_subject_action_and_time_guards(self):
        for s in (
          f"{PUB} has launched new programmatic video placements.",
          f"{PUB} announces an advertising partnership with Local Brands.",
          f"{PUB} reports 12% year-on-year growth in ad revenue.",
          f"{PUB} expanded existing ad inventory to its free tier.",
        ):
            self.assertEqual(feed.commercial_news_fact(s,PUB,DAY),s)
        for s in (
          f"{PUB} previously launched an ad monetization program.",
          f"{PUB} launched a programmatic ad revenue initiative in 2024.",
          f"{PUB} might launch a programmatic ad revenue initiative.",
          f"{PUB} announced it did not implement programmatic ad revenue expansion.",
          f"{PUB} reports ad revenue.",
          f"{PUB} discusses programmatic ad revenue.",
          f"Other Company launches a programmatic partnership with {PUB}.",
          f"{PUB} announces a user acquisition campaign with increased ad spend.",
          f"{PUB} has been featured in a discussion about programmatic advertising.",
          f"{PUB} announced that it could test programmatic demand.",
          f"{PUB} announces a funding round to expand programmatic ad monetization.",
          f"{PUB} announces appointment of its new CEO to manage the ad revenue business.",
          f"{PUB} announces plans to launch programmatic inventory next year.",
          f"{PUB} reports a future growth forecast in ad revenue.",
          f"{PUB} announces that it will launch programmatic inventory.",
        ):
            self.assertEqual(feed.commercial_news_fact(s,PUB,DAY),"",s)

    def test_authenticated_collector_then_qualification(self):
        from streamlit.testing.v1 import AppTest
        c=core.db(":memory:");self.addCleanup(c.close);feed.init(c)
        _,ident=registered(c,1,HOST,PUB)
        now=time.time();today=core.now()[:10];url="https://"+HOST+"/feed"
        links=["https://"+HOST+"/news/"+str(i) for i in range(3)]
        entries=[("New funding announcement",f"{PUB} previously implemented programmatic ad monetization in 2022."),
                 ("Programmatic advertising update",f"Another Company announced new programmatic ad placements for {PUB}."),
                 ("New advertising partnership",f"{PUB} announces a new programmatic advertising partnership.")]
        rss="<rss><channel>"+"".join(f"<item><title>{title}</title><link>{link}</link><pubDate>{today}T00:00:00Z</pubDate></item>" for (title,body),link in zip(entries,links))+"</channel></rss>"
        net=Net({url:rss,**{link:"<article>"+body+"</article>" for (_,body),link in zip(entries,links)}})
        self.assertEqual(feed.check_news(c,net,{"company":PUB,"url":url,"approved":True},now),"checked")
        cards=feed.cards(c);self.assertEqual(len(cards),1);x=cards[0]
        self.assertEqual(x["source"],links[2]);self.assertFalse(x["bundle"])
        self.assertEqual(x["kind"],"Recent official commercial news")
        f=Fixture();f.state["scout_state"].update(shared.snapshot(c))
        rpc=shared.RPC("https://abcdefghijklmnopqrst.supabase.co","fixture-key",f.transport)
        salt=b"0"*16;token=salt.hex()+":"+pbkdf2_hmac("sha256",b"fixture",salt,600000).hex()
        resolved=dict(x,bundle=ident,app="Fixture App",store="https://play.google.com/store/apps/details?id="+ident)
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{"PUBLISHER_SIGNAL_DB":tmp+"/book.sqlite","SCOUT_AUTO_LIMIT":"2"}),patch("scout_shared.configuration",return_value=rpc),patch("scout_shared.run",return_value={"status":"completed","result":{}}),patch("scout_auto.free_ready",return_value=True),patch.object(core.Net,"raw",side_effect=AssertionError("No network")),patch("scout_auto.default_research",return_value=app_brief(resolved,9000)) as research:
            at=AppTest.from_file("streamlit_app.py");at.secrets["PUBLISHER_SIGNAL_ACCESS"]=token
            at.run(timeout=30);at.sidebar.text_input[0].set_value("fixture");at.sidebar.button[0].click().run(timeout=30)
            self.assertFalse(at.exception)
            self.assertTrue(any("Publisher-led advertising change" in w.value for w in at.markdown))
            self.assertFalse(any("New funding announcement" in w.value for w in at.markdown))
            at.button(key="scout_run_today").click().run(timeout=30)
            self.assertFalse(at.exception)
            self.assertEqual([call.args[0] for call in research.call_args_list],[ident])
            self.assertTrue(any("1 qualified, draft-ready" in w.value for w in at.caption))
            self.assertEqual(sum(x.label=="Email draft" for x in at.text_area),1)
        self.assertFalse(f.budget)

if __name__=="__main__":unittest.main()
