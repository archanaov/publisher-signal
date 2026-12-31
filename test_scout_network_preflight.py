import socket,time,unittest
from unittest.mock import patch
from test_scout_shared import Fixture
import scout_shared as shared
import gtm_scout_feed as feed
import gtm_scout_core as core

WATCHES=[{'label':'One','url':'https://one.example/sellers.json','system':'one.example','approved':True},
         {'label':'Two','url':'https://two.example/sellers.json','system':'two.example','approved':True},
         {'label':'Unapproved','url':'https://unapproved.example/sellers.json','system':'unapproved.example','approved':False}]

class NetworkPreflight(unittest.TestCase):
    def setUp(self):
        self.fixture=Fixture();self.fixture.state['scout_state']['watches']=WATCHES
        self.rpc=shared.RPC('https://abcdefghijklmnopqrst.supabase.co','fixture-key',self.fixture.transport)
    def test_temporary_outage_protects_budget_and_due_state(self):
        prior={'sentinel':{'at':1,'status':'baseline'}}
        self.fixture.state['scout_state']['attempts']=prior.copy()
        with patch('scout_shared.socket.getaddrinfo',side_effect=socket.gaierror(socket.EAI_AGAIN,'temporary DNS')) as dns,patch('gtm_scout_feed.daily') as daily:
            out=shared.daily_worker(self.rpc,qualify=True)
        self.assertEqual(out['status'],'partial');self.assertEqual(out['coverage']['status'],'no_valid_reads');self.assertEqual(out['research']['status'],'scan_incomplete')
        daily.assert_not_called();self.assertEqual(dns.call_count,2)
        self.assertEqual([x.args[0] for x in dns.call_args_list],['one.example','two.example'])
        self.assertEqual(self.fixture.budget,[]);self.assertNotIn('scout_precharge',self.fixture.calls)
        self.assertEqual(self.fixture.state['scout_state']['attempts'],prior)
        self.assertFalse(self.fixture.claimed)
    def test_one_resolving_host_does_not_global_stop(self):
        c=shared.mirror(self.fixture.response());self.addCleanup(c.close)
        with patch('scout_shared.socket.getaddrinfo',side_effect=[socket.gaierror(socket.EAI_AGAIN,'temporary'),[(None,)]]) as dns:
            self.assertIsNone(shared.dns_preflight(c))
        self.assertEqual(dns.call_count,2)
    def test_only_due_and_approved_hosts_and_distinct_hostname(self):
        c=shared.mirror(self.fixture.response());self.addCleanup(c.close)
        feed.put(c,'attempts',{feed.feed_id(WATCHES[0]):{'at':time.time(),'status':'failed'}})
        with patch('scout_shared.socket.getaddrinfo') as dns:
            self.assertIsNone(shared.dns_preflight(c));dns.assert_not_called()
    def test_specific_nonexistent_host_not_global_failure(self):
        c=shared.mirror(self.fixture.response());self.addCleanup(c.close)
        with patch('scout_shared.socket.getaddrinfo',side_effect=socket.gaierror(socket.EAI_NONAME,'no name')):
            self.assertIsNone(shared.dns_preflight(c))
if __name__=='__main__':unittest.main()
