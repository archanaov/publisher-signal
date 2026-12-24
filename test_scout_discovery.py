import unittest,sqlite3,time,json
import gtm_scout_core as core,gtm_scout_feed as f,gtm_scout_tab as tab
from scout_discovery import store_key,check
from unittest.mock import patch

class TestDiscovery(unittest.TestCase):
 def setUp(self):
  self.c=core.db(':memory:');f.init(self.c);self.t=time.time()
 def test_strict_threshold(self):
  ctx=dict(files={},boards={},at=core.now())
  v=dict(segment='App',quality='Confirmed',inventory='Yes',geo='Yes',mau_source='https://appgoblin.info/apps/com.example.app',mau_period=core.now()[:10])
  for dau,mau,expected in [(5000,7000,'Below criteria'),(5001,7000,'Qualified'),(5000,7001,'Qualified'),(4999,'','Needs evidence')]:
   self.assertEqual(core.assess({},ctx,dict(v,audience=str(dau),appgoblin_mau=str(mau)))['gate'],expected)
  v['mau_source']='https://other.example.org/apps/com.example.app'
  self.assertEqual(core.assess({},ctx,dict(v,audience='5000',appgoblin_mau='7001'))['gate'],'Needs evidence')
 def test_candidate(self):
  host='https://publisher.example.org'
  feed=host+'/rss';article=host+'/news';bundle='com.example.puzzle'
  store='https://play.google.com/store/apps/details?id='+bundle+'&hl=en'
  day=core.now()[:10]
  x={"@type":"SoftwareApplication","operatingSystem":"ANDROID","url":store,"name":"Example Puzzle","author":{"name":"Example Games","url":host}}
  html='<html><body><h1>Example Puzzle</h1>Contains ads<script type="application/ld+json">'+json.dumps(x)+'</script></body></html>'
  raw={feed:'<rss><channel><item><title>Example Puzzle launches</title><link>'+article+'</link><pubDate>'+day+'</pubDate></item></channel></rss>',article:'<h1>Example Puzzle launched</h1><a href="https://play.google.com/store/apps/details?id='+bundle+'">Download</a>',store:html}
  class Net:
   def get(self,url):return raw[url]
  check(self.c,Net(),dict(url=feed,approved=True),self.t,f,core)
  cards=f.cards(self.c)
  self.assertEqual(len(cards),1);self.assertTrue(f.actionable(cards[0]))
  self.assertEqual(cards[0]['bundle'],bundle);self.assertEqual(cards[0]['qualification'],'Research candidate')
  tab.set_completed(self.c,cards[0],True)
  self.assertTrue(tab.is_completed(self.c,dict(company="Example Games Inc.",bundle="com.example.other")))
 def test_store_link(self):
  self.assertIsNone(store_key("https://example.org/store/apps/details?id=com.example.puzzle"))
  self.assertIsNone(store_key("https://play.google.com/store/apps/details?id=com.example.puzzle&id=com.fake.app"))
  self.assertEqual(store_key("https://apps.apple.com/us/app/example/id12345678"),"12345678")

 def test_preserve_old_global_and_source_caps(self):
  c=self.c;now=time.time()
  c.executemany("insert into budget values(?)",[(now,)]*60);c.commit()
  n=core.Net(c)
  with patch.object(core.socket,"getaddrinfo",return_value=[(0,0,0,0,("169.254.169.254",443))]):
   with self.assertRaisesRegex(ValueError,"blocked IP"):n.raw("example.org","/robots.txt")
  self.assertEqual(c.execute("select count(*) from budget").fetchone()[0],61)
  f.put(c,"network_limits",{"example.org":{"attempts":[now]*30,"until":0}});c.commit()
  with patch.object(core.socket,"getaddrinfo",side_effect=AssertionError("No network")):
   with self.assertRaisesRegex(ValueError,"host budget"):core.Net(c).raw("example.org","/robots.txt")
  self.assertEqual(c.execute("select count(*) from budget").fetchone()[0],61)
  n.run_count=60
  with self.assertRaisesRegex(ValueError,"per-run"):n.raw("other.example.org","/robots.txt")
  c.executemany("insert into budget values(?)",[(now,)]*239);c.commit()
  with self.assertRaisesRegex(ValueError,"rolling-day"):core.Net(c).raw("other.example.org","/robots.txt")
 def test_persistent_429(self):
  class Resp:
   status=429
   def getheader(self,h,d=None):return "172800" if h=="Retry-After" else d
  class Conn:
   def __init__(self,*a,**k):pass
   def request(self,*a,**k):pass
   def getresponse(self):return Resp()
   def close(self):pass
  with patch.object(core.socket,"getaddrinfo",return_value=[(0,0,0,0,("8.8.8.8",443))]),patch.object(core.urllib.request,"getproxies",return_value={}),patch.object(core.http.client,"HTTPSConnection",Conn):
   with self.assertRaisesRegex(ValueError,"429"):core.Net(self.c).raw("example.org","/robots.txt")
  self.assertGreaterEqual(f.get(self.c,"network_limits",{})["example.org"]["until"],self.t+172800)
  with patch.object(core.socket,"getaddrinfo",side_effect=AssertionError("No network")):
   with self.assertRaisesRegex(ValueError,"cooldown"):core.Net(self.c).raw("example.org","/robots.txt")
  self.assertEqual(self.c.execute("select count(*) from budget").fetchone()[0],1)
