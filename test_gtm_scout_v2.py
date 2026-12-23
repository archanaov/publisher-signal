import unittest, tempfile, json
import gtm_scout_evidence as e, gtm_scout_core as s

BA='id,name,publisher,source,as_of,verified,audience,quality,inventory,geo,person,roleURL,owner,route,contact\n'
record='10024,Example,Studio,https://example.org/report,2024-01-01,YES,5000,Confirmed,Yes,Yes,Alex - Studio - CRO,https://example.org/role,Verified,https://example.org/contact,Verified\n'
AG='store_id,app_name,developer_name,source_url,as_of,release_date,sdks,audience,quality,inventory,geo\n10024,Example,Studio,https://example.org/data,2024-01-01,2023-01-01,ads,99000,Confirmed,Yes,Yes\n'
class Offline(unittest.TestCase):
    def setUp(self):
        old=s.DB
        self.addCleanup(setattr,s,'DB',old)
        s.DB=':memory:'
        self.c=s.db()
        self.r=dict(boards={},files={},apps={},at='',errors={})
    def import_csv(self,raw,kind='BA'):
        with self.c:s.ingest(self.c,dict(kind=kind,raw=raw))
    def row(self):return s.records(self.c,self.r)[0]
    def test_import(self):
        self.import_csv(AG,'AppGoblin')
        self.assertEqual(self.row()['queue'],'Hold')
        self.assertEqual(self.row()['fit'],0)
        self.import_csv(BA+record.replace('Confirmed','Estimate'))
        self.assertEqual(self.row()['gate'],'Needs evidence')
        self.import_csv(BA+record)
        self.assertEqual(self.row()['queue'],'Qualified')
        self.assertEqual(self.row()['owner'],'Verified')
        self.assertIn('2024-01-01',self.row()['source'])
        self.assertIn('Qualified',s.page(self.c))
    def test_atomic(self):
        for change in ['NO','', 'no']:
            with self.assertRaises(ValueError):self.import_csv(BA+record+record.replace('YES',change))
            self.assertFalse(s.records(self.c,self.r))
        with self.assertRaises(ValueError):self.import_csv(AG.replace('example.org/data','example.org/data?token=abc'),'AppGoblin')
    def test_job(self):
        u='https://boards-api.greenhouse.io/v1/boards/studio/jobs'
        j=dict(title='Head of Ad Operations',url='https://job-boards.greenhouse.io/studio/jobs/12',updated=s.now())
        jobs=[j,j,dict(j,title='Ads engineer',url=j['url']+'1'),dict(j,url=j['url'].replace('studio','wrong')+'2')]
        self.r.update(at=s.now(),boards={u:jobs},apps={'10024':dict(jobs=u,name='Game',publisher='Studio')},chart='')
        d=self.row()
        self.assertEqual((d['unique_postings'],d['primary'],d['growth'],d['fit'],d['queue']),(3,1,0,0,'Research first'))
    def test_discovery(self):
        self.import_csv('id,name,publisher,source,as_of,verified,launch\n10025,New,Studio,https://example.org/news,'+s.now()[:10]+',YES,'+s.now()[:10])
        self.assertEqual(self.row()['growth'],2)
        self.assertEqual(self.row()['queue'],'Research first')
