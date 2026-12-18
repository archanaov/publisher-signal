import os
import streamlit as st
from signal_engine import Desk
from evidence_library import Bookmarks, HUBS, KINDS

st.set_page_config(page_title="Publisher Signal",page_icon="📡")
st.title("Publisher Signal")
st.caption("Research an app or publisher using public evidence. Drafts only.")
analysis_tab,library_tab=st.tabs(["Analyze","Evidence library"])
book=Bookmarks(os.environ.get("PUBLISHER_SIGNAL_DB", "publisher_signal.sqlite"))
with analysis_tab:
    with st.form("research"):
        target=st.text_input("App store URL, bundle ID, or company name",max_chars=250)
        submit=st.form_submit_button("Research")
    if submit:
        st.session_state.pop("brief",None)
        try:
            with st.spinner("Checking the store and partner case studies…"):
                st.session_state.brief=Desk().research(target)
        except ValueError as error:
            st.error(str(error))
    if "brief" in st.session_state:
        r=st.session_state.brief
        if r["identity"]:
            i=r["identity"]
            st.subheader(i["app"])
            st.write(i["publisher"])
            st.link_button("Official store evidence",i["source"])
            if i["ads_disclosed"]:
                st.caption("Store listing discloses ads. Active mediation, traffic, and placements are unverified.")
        else:
            st.warning("Could not verify the publisher from an exact store listing.")
        for err in r["errors"]:
            st.error(err)
        report=r.get("appgoblin")
        if report:
            st.link_button("AppGoblin app report",report["source"])
            if report["status"]=="disabled":
                st.caption("AppGoblin API is not connected. Its figures did not inform this opener.")
            elif report["status"]!="ok":
                st.caption("AppGoblin did not return a complete report. " + "; ".join(report.get("errors",[])))
            summaries=report.get("summaries",{})
            for name,value in summaries.get("summary",{}).get("metrics",{}).items():
                st.write(f"{name}: {value:,.0f}")
            sdk=summaries.get("sdk_scan",{})
            for category,companies in sdk.get("detections",{}).items():
                st.write(f"SDK detection ({category}): " + ", ".join(companies))
            if sdk.get("detections"):
                st.caption(sdk["interpretation"])
            weeks=summaries.get("weekly_global_estimates",{}).get("weeks")
            if weeks:
                with st.expander("AppGoblin weekly estimates"):
                    st.caption("Modeled figures, not publisher-reported traffic or revenue.")
                    st.dataframe(weeks)
        st.subheader("Public partner evidence")
        for item in r["evidence"]:
            st.link_button(item["title"], item["source"])
            st.caption(f"{item['kind']} · {item['scope']} · published {item['date'] or 'date not confirmed'}")
        if not r["evidence"]:
            st.caption("No matching partner case study surfaced in this search.")
        if r.get("pitch"):
            rec=r["recommendation"]
            st.subheader(rec["angle"])
            st.write(rec["why"])
            st.link_button("Evidence behind this opener",rec["source"])
            st.text_area("Draft only", r["pitch"],height=150)
        st.caption(f"{r['searches']} search calls · {r['elapsed_sec']} s")
        if r["identity"]:
            saved=book.find(r["identity"]["publisher"])
            if saved:
                st.subheader("Your reviewed source links")
                for item in saved:
                    st.link_button(item["title"],item["url"])
                    st.caption(f"{item['kind']} · reviewed {item['reviewed']} · {item['note']}")
with library_tab:
    st.subheader("Where to find useful evidence")
    for name,url,purpose in HUBS:
        st.link_button(name,url)
        st.caption(purpose)
    st.caption("Live search still looks beyond these hubs. This library stores your reviewed direct links and notes, not scraped pages or saved search results.")
    with st.form("add_bookmark"):
        st.subheader("Save a reviewed source")
        title=st.text_input("Article title")
        url=st.text_input("Direct source URL")
        publisher=st.text_input("Publisher")
        kind=st.selectbox("Evidence type",KINDS)
        tag=st.text_input("App or market tags")
        date=st.text_input("Publication date (YYYY-MM-DD, optional)")
        note=st.text_area("Your own note (optional)",max_chars=500)
        if st.form_submit_button("Save source"):
            try:
                book.save(url,title,publisher,kind,tag,date,note)
                st.success("Source saved.")
            except ValueError as error:
                st.error(str(error))
    term=st.text_input("Find a saved link by publisher, app, or market")
    for item in book.find(term):
        st.link_button(item["title"],item["url"])
        st.caption(f"{item['publisher']} · {item['kind']} · {item['published'] or 'date unknown'} · {item['tag']}")
        if item["note"]:
            st.write(item["note"])

    with st.expander("Back up or restore your links"):
        st.caption("On Render Free, saved links can disappear when the service sleeps or restarts. Download a backup after making changes.")
        st.download_button("Download bookmark backup",book.backup(),file_name="publisher-signal-bookmarks.json",mime="application/json")
        upload=st.file_uploader("Restore from a backup",type=["json"])
        if st.button("Restore saved links",disabled=upload is None):
            try:
                st.success(f"Restored {book.restore(upload.getvalue())} new links. Existing links were kept.")
            except ValueError as error:
                st.error(str(error))
