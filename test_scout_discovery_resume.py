"""Synthetic end-to-end RSS -> exact app -> Scout shortlist, no live providers."""
import contextlib,hashlib,json,time,unittest
from unittest.mock import patch
from datetime import datetime,timezone
import gtm_scout_core as core
import gtm_scout_feed as f
import scout_discovery as d
import scout_auto as auto
from test_scout_auto import app_brief
from gtm_scout_tab import publisher_key

HOST="https://news.example.org"
RSS=HOST+"/rss"
A=HOST+"/a";B=HOST+"/b"
def bundle(i):return "com.example.app"+str(i)
def store(i):return "https://play.google.com/store/apps/details?id="+bundle(i)
def request_store(i):return store(i)+"&hl=en"
def listing(i,ads=True):
    x={"@type":"SoftwareApplication","operatingSystem":"ANDROID","url":store(i),"name":f"Example App {i}","author":{"name":f"Publisher {i}","url":f"https://publisher{i}.example.org"}}
    return f'<body><h1>Example App {i}</h1>{"Contains ads" if ads else "Offers subscriptions"}<script type="application/ld+json">'+json.dumps(x)+'</script></body>'
def article(*ids):
    return "<main>"+"".join(f'<p>Example App {i} launched.</p><a href="{store(i)}">Download</a>' for i in ids)+"</main>"
def rss(*links):
    return "<rss><channel>"+"".join(f"<item><title>New app launch</title><link>{u}</link><pubDate>{core.now()[:10]}</pubDate></item>" for u in links)+"</channel></rss>"
class Net:
    def __init__(self,values):self.values=values;self.calls=[];self.run_count=0
    def get(self,url,*args):
        self.calls.append(url);self.run_count+=1
        v=self.values[url]
        if isinstance(v,Exception):raise v
        return v

class Resume(unittest.TestCase):
    def setUp(self):
        self.c=core.db(":memory:");f.init(self.c);self.addCleanup(self.c.close)
        self.now=time.time()-2*f.DAY
        f.put(self.c,"chart_countries",[])
        self.w={"url":RSS,"approved":True}
        f.put(self.c,"watches",[])
        f.put(self.c,"discovery_watches",[self.w]);self.c.commit()
        self.key="discover:"+hashlib.sha256(RSS.encode()).hexdigest()[:24]
    def run_check(self,net,days=0):
        return d.check(self.c,net,self.w,self.now+days*f.DAY,f,core)
    def test_partial_store_failure_preserves_card_then_resumes_and_qualifies(self):
        n=Net({RSS:rss(A,B),A:article(1,2),B:article(3),request_store(1):listing(1),
               request_store(2):OSError("temporary DNS"),request_store(3):listing(3)})
        outcome=self.run_check(n)
        self.assertEqual(f.coverage({"aux":{"discovery":outcome}})["status"],"partial")
        self.assertEqual(outcome["failed"],[A]);self.assertIn(B,outcome["deferred"])
        self.assertEqual([x["bundle"] for x in f.cards(self.c)],[bundle(1)])
        self.assertEqual(f.get(self.c,self.key,[]),[])
        self.assertEqual(self.run_check(n),"not due")
        n.values[request_store(2)]=listing(2)
        outcome=self.run_check(n,1)
        self.assertEqual(f.coverage({"aux":{"discovery":outcome}})["status"],"verified")
        self.assertEqual(n.calls.count(request_store(1)),1)
        self.assertEqual(n.calls.count(request_store(2)),2)
        self.assertEqual(set(f.get(self.c,self.key,[])),{A,B})
        self.assertEqual(set(x["bundle"] for x in f.cards(self.c)),{bundle(1),bundle(2),bundle(3)})
        # Qualification runs one bounded successful scan's discoveries;
        # the exact store-backed result, not article wording, supplies audience.
        cards={x["bundle"]:x for x in f.cards(self.c)}
        called=[]
        def research(ident):
            called.append(ident)
            return app_brief(cards[ident],8000 if len(called)==1 else 7000)
        @contextlib.contextmanager
        def change():yield
        with patch.dict("os.environ",{"SCOUT_AUTO_LIMIT":"2"}):
            self.assertEqual(auto.execute(self.c,change,research=research,ready=lambda:True)["finished"],2)
            self.assertEqual(len(set(called)),2)
            records=auto.summary(self.c)["records"]
            self.assertEqual({r["status"] for r in records.values()},{"ready","hold"})
            self.assertTrue(any("Hi Team" in r.get("body","") for r in records.values()))
            self.assertTrue(all("body" not in r for r in records.values() if r["status"]=="hold"))
            self.assertEqual(auto.execute(self.c,change,research=research,ready=lambda:True)["finished"],0)
    def test_four_store_links_bounded_and_resumed(self):
        n=Net({RSS:rss(A),A:article(1,2,3,4),**{request_store(i):listing(i) for i in range(1,5)}})
        first=self.run_check(n)
        self.assertIn(A,first["deferred"]);self.assertEqual(len(f.cards(self.c)),3)
        self.assertNotIn(A,f.get(self.c,self.key,[]))
        second=self.run_check(n,1)
        self.assertEqual(second["deferred"],[]);self.assertEqual(len(f.cards(self.c)),4)
        self.assertTrue(all(n.calls.count(request_store(i))==1 for i in range(1,5)))
        self.assertIn(A,f.get(self.c,self.key,[]))
    def test_broken_article_stops_same_host_and_rotates_next_day(self):
        n=Net({RSS:rss(A,B),A:OSError("503"),B:article(3),request_store(3):listing(3)})
        first=self.run_check(n)
        self.assertEqual(first["failed"],[A]);self.assertNotIn(B,n.calls)
        second=self.run_check(n,1)
        self.assertEqual(second["failed"],[A]);self.assertIn(B,n.calls)
        self.assertEqual([x["bundle"] for x in f.cards(self.c)],[bundle(3)])
    def test_only_main_app_link_and_local_actual_signal_qualified(self):
        actual=article(1)
        # Article text names sibling in unrelated paragraph; footers and
        # planned launch should never be assigned a fresh prospect signal.
        mixed=actual.replace("</main>",
           f'<p>Example App 2 is a separate utility.</p><p>Another company recorded growth.</p><a href="{store(2)}">Utility</a>'
           f'<p>Example App 3 will launch.</p><a href="{store(3)}">Coming soon</a></main>'
           f'<footer>Example App 4 launches.<a href="{store(4)}">Related</a></footer>')
        n=Net({RSS:rss(A),A:mixed,**{request_store(i):listing(i) for i in range(1,5)}})
        self.run_check(n)
        self.assertEqual([x["bundle"] for x in f.cards(self.c)],[bundle(1)])
        self.assertNotIn(request_store(4),n.calls)
    def test_negative_ad_disclosure_not_a_new_prospect(self):
        bad=listing(1).replace("Contains ads","Not contains ads")
        n=Net({RSS:rss(A), A:article(1), request_store(1):bad})
        self.run_check(n)
        self.assertFalse(f.cards(self.c))
    def test_restricted_or_invalid_store_not_completed(self):
        n=Net({RSS:rss(A),A:article(1),request_store(1):'<html><meta name="robots" content="noarchive"></html>'})
        result=self.run_check(n)
        self.assertEqual(result["failed"],[A]);self.assertFalse(f.cards(self.c))
        self.assertNotIn(A,f.get(self.c,self.key,[]))
    def test_waiting_ios_is_resumed_only_after_verified_ad_inventory(self):
        ident="1234567890";store_url="https://apps.apple.com/us/app/example-ios/id"+ident
        lookup="https://itunes.apple.com/lookup?id="+ident
        body=article(1).replace("</main>",f'<p>Example iOS launched.</p><a href="{store_url}">Download</a></main>')
        n=Net({RSS:rss(A,B),A:body,B:article(3),request_store(1):listing(1),request_store(3):listing(3),
               lookup:json.dumps({"results":[{"trackId":int(ident),"trackViewUrl":store_url,"artistName":"Example iOS Publisher","trackName":"Example iOS"}]})})
        # Actual Scout daily runner with synthetic, exact source responses.
        def daily(day):
            r=f.daily(self.c,clock=self.now+day*f.DAY,net=n)
            return r["aux"]["app discovery "+RSS]
        n.values["https://publisher1.example.org/app-ads.txt"]="network.example.org, test, DIRECT"
        n.values["https://publisher3.example.org/app-ads.txt"]="network.example.org, test3, DIRECT"
        n.values["https://ios.example.org/app-ads.txt"]="network.example.org, ios, DIRECT"
        first=daily(0)
        self.assertIn(A,first["deferred"]);self.assertNotIn(A,f.get(self.c,self.key,[]))
        self.assertEqual({x["bundle"] for x in f.cards(self.c)},{bundle(1),bundle(3)})
        self.assertNotIn(lookup,n.calls)
        second=daily(1)
        self.assertIn(A,second["deferred"]);self.assertEqual(n.calls.count(A),1)
        # A reviewed store-to-domain record alone isn't ad evidence.
        row={"app":"Example iOS","company":"Example iOS Publisher","store":store_url,"website":"https://ios.example.org","domain":"ios.example.org","ad_evidence":"","ad_evidence_at":""}
        apps=f.apps(self.c);apps[ident]=row;f.put(self.c,"apps",apps);self.c.commit()
        third=daily(2)
        self.assertIn(A,third["deferred"]);self.assertEqual(n.calls.count(A),1)
        row.update(ad_evidence="https://ios.example.org/app-ads.txt",ad_evidence_at=core.now()[:10])
        f.put(self.c,"apps",apps);self.c.commit()
        fourth=daily(3)
        self.assertIn(A,f.get(self.c,self.key,[]));self.assertNotIn(A,fourth["deferred"])
        self.assertEqual(n.calls.count(lookup),1);self.assertEqual(n.calls.count(request_store(1)),1)
        cards=[x for x in f.cards(self.c) if x["bundle"]==ident]
        self.assertEqual(len(cards),1);self.assertEqual(cards[0]["programmatic_evidence"],row["ad_evidence"])
        self.assertTrue(f.actionable(cards[0]))

    def test_disabled_watch_does_not_starve_approved_daily_runner(self):
        off={"url":HOST+"/off","approved":False}
        upcoming={"url":HOST+"/later","approved":True}
        f.put(self.c,"discovery_watches",[off,self.w,upcoming]);self.c.commit()
        n=Net({RSS:rss(A),A:article(1),request_store(1):listing(1),
               "https://publisher1.example.org/app-ads.txt":"network.example.org, test, DIRECT",
               upcoming["url"]:rss()})
        result=f.daily(self.c,clock=self.now,net=n)
        self.assertIn(RSS,n.calls);self.assertNotIn(off["url"],n.calls)
        self.assertIn(upcoming["url"],result["aux"]["discovery rotation"]["deferred"])
        self.assertEqual([x["bundle"] for x in f.cards(self.c)],[bundle(1)])
        f.daily(self.c,clock=self.now+f.DAY,net=n)
        self.assertIn(upcoming["url"],n.calls)

if __name__=="__main__":unittest.main()
