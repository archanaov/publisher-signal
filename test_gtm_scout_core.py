import unittest,tempfile,threading,urllib.request as req,urllib.parse,os
from unittest.mock import patch
import gtm_scout_core as s
import csv,json
class Fixture:
    step=0
    def get(self,u):
        if 'marketingtools' in u:
            a=[dict(id=str(i),name='Example',artistName='Studio',url='https://example.org',releaseDate='2021-01-01') for i in range(10000,10025)]
            if self.step==2:a.reverse()
            return json.dumps(dict(feed=dict(results=a,country='in',updated=str(self.step))))
        if 'lookup' in u:return json.dumps(dict(results=[dict(trackId=10024,trackName='Game',artistName='Studio',releaseDate='2021-01-01',sellerUrl='https://example.org/game',trackViewUrl='https://example.org')]))
        if 'greenhouse' in u:return '{"jobs":[{"title":"Ad Ops","absolute_url":"https://example.org/job","updated_at":"2021-01-01"}]}'
        assert u=='https://example.org/app-ads.txt'
        return ['EXAMPLE.org., Ab, direct # test','example.org, Ab, DIRECT\nbad','example.org, Ab, RESELLER\nx.org,B,DIRECT'][self.step]
class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.old=s.DB;s.DB=self.tmp.name+'/db';self.addCleanup(setattr,s,'DB',self.old)
    def test_ui(self):
        server=s.HTTPServer(('127.0.0.1',0),s.Handler)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        self.addCleanup(server.server_close);self.addCleanup(server.shutdown)
        base='http://127.0.0.1:'+str(server.server_port)
        def post(path,**p):return req.urlopen(req.Request(base+path,urllib.parse.urlencode(p).encode(),{'Origin':base})).read()
        f=Fixture()
        with patch.object(s.Net,'get',f.get),patch.object(s,'trusted',return_value=['example.org']):
            for f.step in range(3):html=post('/scan',seeds='10024:studio',country='in',limit=2)
        self.assertIn(b'Authorization change',html)
        self.assertIn(b'Chart rise',html)
        self.assertIn(b'1 matching jobs',html)
        post('/review',id='10024',quality='Confirmed',audience='5001',inventory='Yes',geo='Yes',source='https://example.org',status='Accepted')
        for path in ['/all.csv','/clay.csv']:
            rows=list(csv.DictReader(req.urlopen(base+path).read().decode().splitlines()))
            self.assertEqual(rows[0]['gate'],'Qualified')
            self.assertEqual(rows[0]['status'],'Accepted')
        runs=json.load(req.urlopen(base+'/history.json'))
        self.assertFalse(runs[1]['files'])
        d=next(iter(runs[-1]['files'].values()))
        self.assertEqual(d['removed'],['example.org Ab DIRECT'])
        self.assertEqual(len(d['added']),2)
        self.assertEqual(d['prior'],runs[0]['at'])
        with self.assertRaises(req.HTTPError):req.urlopen(base+'/scan',b'x')
    def test_limits(self):
        c=s.db();c.executemany('insert into budget values(?)',[(s.time.time(),)]*300)
        with self.assertRaises(ValueError):s.scan(c,'in','',1)
    def test_ssrf(self):
        for h in ['127.0.0.1','localhost','[::1]','foo.internal']:
            with self.assertRaises(ValueError):s.host('https://'+h)
        with patch.object(s.socket,'getaddrinfo',return_value=[(0,0,0,0,('169.254.169.254',443))]):
            with self.assertRaises(ValueError):s.Net(s.db()).get('https://example.org/app-ads.txt')
    def test_robots(self):
        self.assertFalse(s.allowed('User-agent: *\nDisallow: /*ads.txt$', '/app-ads.txt'))
        self.assertTrue(s.allowed('User-agent: *\nDisallow: /other','/app-ads.txt'))
    def test_gates(self):
        for mode,count,q,expect in [('App',5000,'Estimate','Needs evidence'),('App',4999,'Confirmed','Needs evidence'),('Website',500000,'Confirmed','Qualified'),('Website',499999,'Confirmed','Below criteria'),('App','','Missing','Needs evidence')]:
            self.assertEqual(s.assess({},dict(files={},boards={},at=s.now()),dict(segment=mode,audience=count,quality=q,inventory='Yes',geo='Yes'))['gate'],expect)
    def test_malformed(self):
        for body in ['','<html>', 'example.org,1,OTHER','x.org,1,DIRECT\nerror']:
            with self.assertRaises(ValueError):s.ads(body)
        self.assertEqual(s.safe(' =SUM()'),"' =SUM()")
if __name__=='__main__':unittest.main()
