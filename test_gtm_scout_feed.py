import tempfile,time,json,sqlite3,unittest
from pathlib import Path
from unittest.mock import patch
import gtm_scout_core as core
import gtm_scout_feed as f
import gtm_scout_tab as tab

A="https://networka.example.org/sellers.json"
B="https://networkb.example.org/sellers.json"
SYS="networka.example.org";SYSB="networkb.example.org"
HOST="publisher.example.org"
BASE=[{"seller_id":str(i),"seller_type":"PUBLISHER","domain":f"pub{i}.example.org"} for i in range(1,7)]
def doc(rows):return json.dumps({"sellers":rows})
def row(sid,domain=HOST,kind="PUBLISHER",private=0):return {"seller_id":sid,"seller_type":kind,"domain":domain,"is_confidential":private}
class Net:
    def __init__(self,data):self.data=data;self.calls=[]
    def get(self,u):self.calls.append(u);v=self.data[u];return v if isinstance(v,str) else (_ for _ in ()).throw(v)
class ScoutFeed(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.p=Path(self.temp.name)/"db.sqlite"
        self.c=core.db(self.p);f.init(self.c);self.addCleanup(self.c.close)
        self.now=time.time()
        f.save_watches(self.c,[{"label":"A","url":A,"system":SYS,"approved":True},{"label":"B","url":B,"system":SYSB,"approved":True}]);self.c.commit()
    def runf(self,n,days=0):return f.run_daily(self.c,n,self.now+days*f.DAY)
    def app(self):
        f.add_app(self.c,{"app":"Demo","publisher":"Example Publisher","source":"https://play.google.com/store/apps/details?id=demo.app","website_links":[{"role":"website","url":"https://"+HOST+"/"}]},"demo.app")
        self.c.commit()
    def test_seed_count_and_disabled(self):
        self.assertEqual(len(f.STARTER),23)
        self.assertEqual(sum(x["approved"] for x in f.STARTER),0)
    def test_exact_integer_seller_id_preserves_namespace_and_strings(self):
        rows,count,_=f.parse_sellers(doc([row(123),row("00123"),row("456")]),SYS)
        self.assertEqual(count,3)
        self.assertEqual(set(rows),{f.ident_key(SYS,"123"),f.ident_key(SYS,"00123"),f.ident_key(SYS,"456")})
        for bad in (True,-1,1.2,1.0,1e5,None):
            with self.assertRaises(ValueError):f.parse_sellers(doc([row(bad)]),SYS)
        with self.assertRaises(ValueError):
            f.parse_sellers(doc([row(123),row("123","other.example.org")]),SYS)
        rows,count,_=f.parse_sellers(doc([row(123),row("123")]),SYS)
        self.assertEqual(count,1)
    def test_new_exact_pair_and_no_intermediary(self):
        self.app()
        n=Net({A:doc(BASE),B:doc(BASE)})
        self.runf(n)
        self.assertEqual(f.cards(self.c),[])
        n.data[A]=doc(BASE+[row("new"),row("secret",kind="PUBLISHER",private=1),row("relay",kind="INTERMEDIARY"),row("ambiguous",kind="BOTH")])
        n.data[B]=doc(BASE+[row("new")])
        n.data["https://"+HOST+"/app-ads.txt"]=SYS+", new, DIRECT\n"+SYS+", relay, DIRECT\n"
        self.runf(n,1)
        cards=f.cards(self.c)
        matches=[x for x in cards if x["bundle"]]
        self.assertEqual(len(matches),1)
        self.assertEqual(matches[0]["label"],"A")
        self.assertEqual(matches[0]["bundle"],"demo.app")
        self.assertEqual(matches[0]["relationship"],"DIRECT")
        self.assertNotIn("secret",json.dumps(f.get(self.c,"feed:"+f.feed_id(f.watches(self.c)[0]),{})))
        self.assertEqual(len([x for x in cards if x["kind"]=="New publisher seller declaration"]),2)
    def test_missing_or_empty_or_malformed_never_removal(self):
        n=Net({A:doc(BASE),B:doc(BASE)})
        self.runf(n)
        n.data[A]='{"sellers":[{"seller_id":"1"'
        n.data[B]='{"sellers":[]}'
        r=self.runf(n,1)
        self.assertEqual(len(r["errors"]),2);self.assertEqual(f.cards(self.c),[])
        n.data[A]=doc(BASE[:-1]);n.data[B]=doc(BASE)
        self.runf(n,2);self.assertEqual(f.cards(self.c),[])
        n.data[A]=ValueError("403")
        self.runf(n,3);self.assertEqual(f.cards(self.c),[])
        n.data[A]=doc(BASE[:-1])
        self.runf(n,4)
        self.assertEqual([x["kind"] for x in f.cards(self.c)],["Declaration absent twice"])
    def test_reappearance_cancels_missing(self):
        n=Net({A:doc(BASE),B:doc(BASE)})
        self.runf(n);n.data[A]=doc(BASE[:-1]);self.runf(n,1);n.data[A]=doc(BASE);self.runf(n,2)
        self.assertFalse(f.cards(self.c))
    def test_confidential_transition_not_removal(self):
        n=Net({A:doc(BASE),B:doc(BASE)})
        self.runf(n);n.data[A]=doc(BASE[:-1]+[row("6","secret.example.org",private=1)])
        self.runf(n,1);self.runf(n,2)
        self.assertFalse(f.cards(self.c))
    def test_conflicting_ids_and_large_contraction(self):
        n=Net({A:doc(BASE),B:doc(BASE)})
        self.runf(n);n.data[A]=doc(BASE+[row("1")]);n.data[B]=doc(BASE[:1])
        self.assertEqual(len(self.runf(n,1)["errors"]),2)
    def test_changed_endpoint_no_comparison(self):
        n=Net({A:doc(BASE),B:doc(BASE)});self.runf(n)
        url="https://other.example.org/sellers.json"
        f.save_watches(self.c,[{"label":"A new","url":url,"system":SYS,"approved":True}]);self.c.commit()
        self.runf(Net({url:doc(BASE+[row("new")])}),1);self.assertEqual(f.cards(self.c),[])
    def test_ledger_blocks_and_daily_bound(self):
        n=Net({A:doc(BASE),B:doc(BASE)})
        with self.c:self.c.executemany("insert into budget values(?)",[(time.time(),)]*300)
        self.runf(n);self.assertEqual(n.calls,[])
    def test_bad_store_or_support(self):
        i={"app":"Demo","publisher":"Example","source":"https://play.google.com/store/apps/details?id=demo.app","website_links":[{"role":"support","url":"https://"+HOST}]}
        with self.assertRaises(ValueError):f.add_app(self.c,i,"demo.app")
        i["website_links"][0]["role"]="website"
        with self.assertRaises(ValueError):f.add_app(self.c,i,"wrong.app")
    def test_backup_new_and_legacy(self):
        n=Net({A:doc(BASE),B:doc(BASE)});self.runf(n)
        with self.c:self.c.execute("insert into budget values(?)",(time.time(),))
        blob=tab.backup(self.c)
        with tab.private_db(Path(self.temp.name)/"restored") as t:
            tab.restore(t,blob);self.assertEqual(tab.quota(t),1);self.assertEqual(len(f.watches(t)),2)
        old=core.db(Path(self.temp.name)/"legacy")
        with old:old.execute("insert into budget values(?)",(time.time(),))
        blob=tab.backup(old);old.close()
        with tab.private_db(Path(self.temp.name)/"legacyrestored") as t:
            tab.restore(t,blob);self.assertEqual(tab.quota(t),1);self.assertEqual(len(f.watches(t)),23)
    def test_hiring_requires_company_link(self):
        url="https://publisher.example.org/careers";board="https://boards-api.greenhouse.io/v1/boards/acme/jobs"
        b={"company":"Example Publisher","company_url":url,"token":"acme","approved":True}
        n=Net({url:"<a href='https://boards.greenhouse.io/acme'>Careers</a>",board:json.dumps({"jobs":[{"id":1,"title":"Ad Monetization Lead","absolute_url":"https://boards.greenhouse.io/acme/jobs/1","updated_at":core.now()}]})})
        f.check_jobs(self.c,n,b,self.now)
        c=f.cards(self.c)[0];self.assertEqual(c["role"],"Ad Monetization Lead");self.assertEqual(c["person"],"")
        self.assertIn("first seen",c["kind"])
        n.data[url]="no link"
        with self.assertRaises(ValueError):f.check_jobs(self.c,n,b,self.now+f.DAY)
    def test_job_close_requires_two_complete_reads_and_generic_role_ignored(self):
        url="https://publisher.example.org/careers";board="https://boards-api.greenhouse.io/v1/boards/acme/jobs"
        b={"company":"Example Publisher","company_url":url,"token":"acme","approved":True}
        def job(i,title):return {"id":i,"title":title,"absolute_url":f"https://boards.greenhouse.io/acme/jobs/{i}","updated_at":core.now()}
        n=Net({url:"<a href='https://boards.greenhouse.io/acme'>Careers</a>",board:json.dumps({"jobs":[job(1,"Ad Monetization Lead"),job(2,"Subscription Monetization Manager")]})})
        f.check_jobs(self.c,n,b,self.now)
        self.assertEqual(len(f.cards(self.c)),1)
        n.data[board]=json.dumps({"jobs":[job(2,"Subscription Monetization Manager")]})
        f.check_jobs(self.c,n,b,self.now+f.DAY)
        self.assertTrue(f.actionable(f.cards(self.c)[0]))
        n.data[board]=json.dumps({"jobs":[{"id":8}]})
        with self.assertRaises(ValueError):f.check_jobs(self.c,n,b,self.now+2*f.DAY)
        self.assertTrue(f.actionable(f.cards(self.c)[0]))
        n.data[board]=json.dumps({"jobs":[job(2,"Subscription Monetization Manager")]})
        f.check_jobs(self.c,n,b,self.now+3*f.DAY)
        self.assertFalse(f.actionable(f.cards(self.c)[0]))
        # Reopen only on an actual verified board observation. Deduplicate the old card.
        n.data[board]=json.dumps({"jobs":[job(1,"Ad Monetization Lead")]})
        f.check_jobs(self.c,n,b,self.now+4*f.DAY)
        self.assertTrue(f.actionable(f.cards(self.c)[0]))
        self.assertEqual(len(f.cards(self.c)),1)
    def test_imported_job_closure_updates_existing_card(self):
        x=f.make_card("Current relevant opening (first seen)","Company","Example",A,core.now(),role="Ad Monetization Lead",ownership_source="https://example.org/careers",event="1")
        f.append_cards(self.c,[x]);f.append_cards(self.c,[dict(x,closed_observed=core.now())])
        self.assertEqual(len(f.cards(self.c)),1);self.assertFalse(f.actionable(f.cards(self.c)[0]))
    def test_news_reads_public_article_not_headline(self):
        url="https://publisher.example.org/feed";link="https://publisher.example.org/news/up"
        date=core.now()[:10]+"T00:00:00Z"
        n=Net({url:f"<rss><channel><item><title>New ad revenue partnership</title><link>{link}</link><pubDate>{date}</pubDate></item></channel></rss>",link:"<article>Example Publisher announces programmatic ad revenue expansion.</article>"})
        f.check_news(self.c,n,{"company":"Example Publisher","url":url,"approved":True},self.now)
        self.assertEqual(len(f.cards(self.c)),1);self.assertIn(link,n.calls)
    def test_chart_same_revision_does_not_overwrite_baseline(self):
        url="https://rss.marketingtools.apple.com/api/v2/in/apps/top-free/25/apps.json"
        ids=[str(100000+i) for i in range(25)]
        def response(values):
            return json.dumps({"feed":{"country":"in","updated":"fixture","results":[{"id":i} for i in values]}})
        n=Net({url:response(ids)})
        self.assertEqual(f.check_chart(self.c,n,clock=self.now),"baseline")
        old=f.get(self.c,"chart:in",{})
        self.assertEqual(f.check_chart(self.c,n,clock=self.now+f.DAY),"not modified")
        self.assertEqual(f.get(self.c,"chart:in",{}),old)
        n.data[url]=response(ids[::-1])
        with self.assertRaisesRegex(ValueError,"Conflicting ranks"):
            f.check_chart(self.c,n,clock=self.now+2*f.DAY)
        self.assertEqual(f.get(self.c,"chart:in",{}),old)
    def test_news_does_not_assign_competitor_hire(self):
        body="Example Publisher reported ad revenue. Another Group appointed Jane Smith as Head of Ad Monetization."
        self.assertIsNone(f.appointment(body,"Another Group appoints Jane Smith","Example Publisher"))
        self.assertEqual(f.appointment("Jane Smith joined Example Publisher as Head of Ad Monetization.","Jane Smith joins Example Publisher","Example Publisher"),("Jane Smith","Head of Ad Monetization"))
    def test_news_bounds_attempts_and_reports_failure(self):
        url="https://publisher.example.org/feed";date=core.now()[:10]+"T00:00:00Z"
        links=[f"https://publisher.example.org/news/{i}" for i in range(15)]
        raw="<rss><channel>"+"".join(f"<item><title>New ad revenue partnership {i}</title><link>{link}</link><pubDate>{date}</pubDate></item>" for i,link in enumerate(links))+"</channel></rss>"
        n=Net({url:raw,**{link:"<article>Another company announces a sponsorship.</article>" for link in links}})
        w={"company":"Example Publisher","url":url,"approved":True}
        self.assertEqual(f.check_news(self.c,n,w,self.now),"checked")
        self.assertEqual(len(n.calls),4)
        self.assertEqual(f.cards(self.c),[])
        n=Net({url:raw,**{link:OSError("429") for link in links}})
        self.assertEqual(f.check_news(self.c,n,w,self.now+f.DAY),"failed: no valid article reads")
        self.assertEqual(n.calls,[url,links[3]])
    def test_dated_name_only_explicit_appointment(self):
        self.assertEqual(f.appointment("Example Publisher appointed Jane Smith as Head of Ad Monetization.","Example Publisher appoints Jane Smith","Example Publisher"),("Jane Smith","Head of Ad Monetization"))
        self.assertIsNone(f.appointment("Jane Smith, Head of Ad Monetization at Example Publisher, discussed the trend.","Jane Smith on ad monetization","Example Publisher"))
        self.assertIsNone(f.appointment("Example Publisher appointed Jane Smith to the board.","Jane Smith named board member","Example Publisher"))
        self.assertIsNone(f.appointment("Example Publisher appointed Jane Smith as Head of Ad Monetization.","Another publisher's new manager","Example Publisher"))
    def test_future_appointment_not_current_or_stale(self):
        from datetime import date
        body="Example Publisher announced the appointment of Alex Smith as Managing Director, Advanced Advertising. Alex will return in January to lead programmatic advertising."
        self.assertEqual(f.appointment(body,"Example Publisher appoints Alex Smith","Example Publisher"),("Alex Smith","Managing Director, Advanced Advertising"))
        self.assertEqual(f.appointment_start(body,"Alex Smith","2026-12-08"),"2027-01")
        self.assertEqual(f.appointment_start("Another Person will join in January.","Alex Smith","2026-12-08"),"")
        c=f.make_card("Official dated monetization appointment","Test","Example Publisher","https://example.org/news","2026-12-08",person="Alex Smith",role="Managing Director, Advanced Advertising",publication_date="2026-12-08",effective_month="2027-01",scope="Will oversee programmatic video.",outreach_angle="Ask about demand for existing video inventory after the announced start.")
        self.assertTrue(f.actionable(c));self.assertTrue(f.fresh_signal(c,date(2027,1,20)));self.assertFalse(f.fresh_signal(c,date(2027,3,20)))
        self.assertIn("incoming",tab.lead_view(c)["contact"])
        self.assertIn("2027-01",tab.lead_view(c)["signal"])
        self.assertIn("existing video",tab.lead_view(c)["pitch"])
        self.assertFalse(f.fresh_signal(dict(c,effective_month=""),date(2027,1,20)))
        self.assertFalse(f.fresh_signal(dict(c,effective_month="2050-01"),date(2027,1,20)))
    def test_verified_role_hint_is_distinct_from_appointment(self):
        c=f.make_card("Recent official commercial news","Example","Example","https://example.org/news","2026-12-21",publication_date="2026-12-21",programmatic_evidence="https://example.org/news",reason="New programmatic video partnership announced.",contact_hint="Jane Smith, Director of Commercial Strategy",contact_source="https://example.org/news",outreach_angle="Ask whether additional video demand fits approved buying routes.")
        self.assertTrue(f.actionable(c));v=tab.lead_view(c)
        self.assertIn("Jane Smith",v["contact"]);self.assertIn("verify role",v["contact"]);self.assertNotIn("appointment",v["priority"]);self.assertIn("approved buying routes",v["pitch"])
        self.assertNotIn("Jane Smith",tab.lead_view(dict(c,contact_source=""))["contact"])
    def test_dashboard_import_monotonic_ledger_preserves_prior_records(self):
        n=Net({A:doc(BASE),B:doc(BASE)});self.runf(n)
        n.data[A]=doc(BASE+[row("new")]);self.runf(n,1)
        t=time.time()
        with self.c:self.c.executemany("insert into budget values(?)",[(t-10,),(t-10,)])
        packet=f.daily_export(self.c,t)
        with tab.private_db(Path(self.temp.name)/"host") as host:
            with host:
                host.execute("insert into budget values(?)",(t-10,))
                host.execute("insert into reviews values(?,?)",("123456789","{}"))
            self.assertEqual(f.import_daily(host,packet,t)["added_ledger"],1)
            self.assertEqual(f.import_daily(host,packet,t)["added_ledger"],0)
            self.assertEqual(tab.quota(host),2)
            self.assertEqual(host.execute("select count(*) from reviews").fetchone()[0],1)
            self.assertEqual(len(f.cards(host)),1)
            self.assertTrue(f.get(host,"external_feed",{}))
            older=json.loads(packet);older["issued"]=t-1
            with self.assertRaises(ValueError):f.import_daily(host,json.dumps(older).encode(),t)
    def test_invalid_root_sellers_shape(self):
        for body in ('{"sellers":{"item":{"seller_id":"one","seller_type":"PUBLISHER","domain":"example.org"}}}','{"sellers":[],"sellers":'+json.dumps(BASE)+'}'):
            with self.assertRaises(ValueError):f.parse_sellers(body,SYS)
    def test_invalid_domain_is_excluded_not_absence(self):
        n=Net({A:doc(BASE),B:doc(BASE)})
        self.runf(n)
        n.data[A]=doc(BASE[:-1]+[row("6","invalidhostname")])
        self.runf(n,1);self.runf(n,2)
        self.assertFalse(f.cards(self.c))
    def test_conflicting_exact_appads_relationship_not_joined(self):
        body=SYS+", new, DIRECT\n"+SYS+", new, RESELLER\n"+SYS+", another, DIRECT\n"
        parsed=f.parse_appads(body,SYS)
        self.assertNotIn(f.ident_key(SYS,"new"),parsed)
        self.assertEqual(parsed[f.ident_key(SYS,"another")],"DIRECT")
    def test_x_robots_tag_and_redirect_denied(self):
        class Response:
            def __init__(self,status,tag):self.status=status;self.tag=tag
            def getheader(self,k):return self.tag if k=="X-Robots-Tag" else None
        class Conn:
            def __init__(self,*a,**k):pass
            def request(self,*a,**k):pass
            def getresponse(self):return response
            def close(self):pass
        for status,tag in [(200,"noarchive"),(200,"otherbot: noai"),(302,None)]:
            response=Response(status,tag)
            with patch("gtm_scout_core.http.client.HTTPSConnection",Conn),patch("gtm_scout_core.socket.getaddrinfo",return_value=[(None,None,None,None,("8.8.8.8",443))]),patch("gtm_scout_core.urllib.request.getproxies",return_value={}):
                with self.assertRaises(ValueError):core.Net(self.c,{SYS}).raw(SYS,"/sellers.json")
    def test_primary_feed_requires_ad_relevance(self):
        generic=f.make_card("Observed chart rise","Store","Example Inc","https://apps.apple.com/in/app/id123456",core.now(),bundle="123456",app="Generic App",reason="Chart rise")
        self.assertFalse(f.actionable(generic))
        allowed=dict(generic,programmatic_evidence="https://example.org/app-ads.txt")
        self.assertTrue(f.actionable(allowed))
        self.assertFalse(f.actionable(f.make_card("New publisher seller declaration","Network",HOST,A,core.now(),reason="Unknown app")))
        self.assertFalse(f.actionable(f.make_card("New exact app-domain authorization","Network",HOST,A,core.now(),reason="No app verification")))
        self.assertTrue(f.actionable(f.make_card("New exact app-domain authorization","Network",HOST,A,core.now(),reason="Verified tuple",bundle="demo.app",seller_source=A,relationship="DIRECT",programmatic_evidence="https://publisher.example.org/app-ads.txt")))
        self.assertTrue(f.actionable(f.make_card("New relevant opening (first seen)","Company","Example Publisher",A,core.now(),role="Ad Monetization Lead",ownership_source="https://publisher.example.org/careers",reason="Official job")))
