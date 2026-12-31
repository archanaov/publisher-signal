"""Research entrypoint regression: stale cached results are never renewed by clicks."""
import os,tempfile,time,unittest
from unittest.mock import patch
from datetime import datetime,timezone
from test_scout_auto import card,app_brief
from gtm_scout_tab import lead_id

class ManualFreshness(unittest.TestCase):
    def run_case(self,related=False,fail=False):
        from streamlit.testing.v1 import AppTest
        x=card(1);key=lead_id(x);r=app_brief(x);r["efficient_early_exit"]=True
        code="""
import streamlit as st
import gtm_scout_core as core
import gtm_scout_feed as feed
from gtm_scout_tab import render_research,lead_id
c=core.db(":memory:")
feed.init(c)
x=st.session_state["test_card"]
if st.session_state.get("test_related"):feed.append_cards(c,[st.session_state["test_related"]])
render_research(st,x,lead_id(x),c)
c.close()
"""
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{"PUBLISHER_SIGNAL_DB":tmp+"/book.sqlite"}),patch("signal_engine.Desk.research",return_value=r) as research:
            at=AppTest.from_string(code)
            # The original signal must predate the research start.
            x["observed"]=datetime.fromtimestamp(time.time()-10,timezone.utc).isoformat()
            at.session_state["test_card"]=x
            at.run(timeout=30)
            at.button(key="scout_research_"+key).click().run(timeout=30)
            self.assertFalse(at.exception)
            self.assertTrue(any(w.label=="Email draft (review and copy)" for w in at.text_area))
            original=at.session_state["scout_research_result"][4]
            self.assertEqual(research.call_count,1)
            if related:
                import gtm_scout_feed as feed
                now=datetime.now(timezone.utc).isoformat()
                at.session_state["test_related"]=feed.make_card(
                    "Recent official commercial news","Official news",x["company"],
                    "https://fixture.example/news",now,publication_date=now[:10],
                    programmatic_evidence="https://fixture.example/news",event="later")
                at.run(timeout=30)
                self.assertFalse(at.exception)
                self.assertFalse(any(w.label=="Email draft (review and copy)" for w in at.text_area))
            if fail:
                at.session_state["completed_briefs"]={}
                research.side_effect=ValueError("Research unavailable")
            at.button(key="scout_research_go_"+key).click().run(timeout=30)
            self.assertFalse(at.exception)
            if fail:
                self.assertEqual(research.call_count,2)
                self.assertFalse(any(w.label=="Email draft (review and copy)" for w in at.text_area))
                return
            self.assertEqual(research.call_count,1)
            self.assertEqual(original,at.session_state["scout_research_result"][4])
            self.assertEqual(any(w.label=="Email draft (review and copy)" for w in at.text_area),not related)
            if related:self.assertTrue(any("New or changed Scout evidence" in i.value for i in at.info))
    def test_cached_click_preserves_original_timestamp(self):self.run_case()
    def test_new_related_signal_holds_cached_manual_draft(self):self.run_case(related=True)
    def test_failed_refresh_hides_prior_draft(self):self.run_case(fail=True)
