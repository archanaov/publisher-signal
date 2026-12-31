from copy import deepcopy
import os,tempfile,unittest
from unittest.mock import patch
from scout_outreach import explicit_target,target_matches
from test_scout_outreach import brief

class Binding(unittest.TestCase):
    def test_exact_platform_binding(self):
        android=brief()['identity']
        self.assertEqual(explicit_target(android['source']),'com.example.train')
        self.assertTrue(target_matches('com.example.train',android))
        self.assertFalse(target_matches('com.other.app',android))
        self.assertFalse(target_matches('ios:com.example.train',android))
        self.assertFalse(target_matches('Example Transit',android))
        ios=deepcopy(android);ios.update(source='https://apps.apple.com/gb/app/train/id123456789',bundle_id='com.example.train')
        self.assertTrue(target_matches('id123456789',ios))
        self.assertTrue(target_matches('ios:com.example.train',ios))
        self.assertFalse(target_matches('com.example.train',ios))
    def test_same_company_sibling_does_not_inherit_verified_dau(self):
        from streamlit.testing.v1 import AppTest
        code='''import streamlit as st
from gtm_scout_tab import render_research
render_research(st,{"company":"Example Transit"},"company")'''
        def response(target,**kw):
            r=brief(1000);r['identity'].update(source='https://play.google.com/store/apps/details?id='+target,app='Sibling' if target=='com.example.sibling' else 'Train Planner');r['appgoblin']['source']='https://appgoblin.info/apps/'+target
            return r
        with tempfile.TemporaryDirectory() as temp,patch.dict(os.environ,{'PUBLISHER_SIGNAL_DB':temp+'/bookmarks.sqlite'}),patch('signal_engine.Desk.research',side_effect=response):
            at=AppTest.from_string(code).run(timeout=30);at.button(key='scout_research_company').click().run(timeout=30)
            self.assertFalse(at.exception);self.assertFalse(at.number_input)
            target=at.text_input(key='scout_research_target_company');target.set_value('com.example.train').run(timeout=30)
            at.number_input[0].set_value(6001)
            next(x for x in at.checkbox if x.label.startswith('I have direct publisher')).check()
            at.button(key='scout_research_go_company').click().run(timeout=30)
            self.assertFalse(at.exception);self.assertTrue(any(w.label=='Email draft (review and copy)' for w in at.text_area))
            at.text_input(key='scout_research_target_company').set_value('com.example.sibling').run(timeout=30)
            self.assertEqual(at.number_input[0].value,0);self.assertFalse(next(x for x in at.checkbox if x.label.startswith('I have direct publisher')).value)
            at.button(key='scout_research_go_company').click().run(timeout=30)
            self.assertFalse(at.exception);self.assertFalse(any(w.label=='Email draft (review and copy)' for w in at.text_area));self.assertTrue(any('audience threshold not established' in w.value for w in at.markdown))
    def test_company_signal_wrong_returned_app_never_qualifies(self):
        from streamlit.testing.v1 import AppTest
        code='''import streamlit as st
from gtm_scout_tab import render_research
render_research(st,{"company":"Example Transit"},"company")'''
        with tempfile.TemporaryDirectory() as temp,patch.dict(os.environ,{'PUBLISHER_SIGNAL_DB':temp+'/bookmarks.sqlite'}),patch('signal_engine.Desk.research',return_value=brief(9000)):
            at=AppTest.from_string(code).run(timeout=30);at.button(key='scout_research_company').click().run(timeout=30)
            at.text_input(key='scout_research_target_company').set_value('com.example.sibling').run(timeout=30)
            at.button(key='scout_research_go_company').click().run(timeout=30)
            self.assertFalse(at.exception);self.assertTrue(any('did not resolve the requested exact app' in x.value for x in at.warning));self.assertFalse(any(w.label=='Email draft (review and copy)' for w in at.text_area))

if __name__=='__main__':unittest.main()
