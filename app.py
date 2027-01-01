import os
from contextlib import nullcontext
from math import ceil
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlsplit
import streamlit as st
from signal_engine import Desk
from pitch import outreach_context_allowed
from pitch import trend_snapshot
from analyze_outreach import format_drafts, first_name
from brief_cache import key as cache_key, get as cache_get, put as cache_put
from source_catalog import catalog_matches

# Only the trusted deployment entry point supplies this server-side flag.
# It is never read from a URL, form, or client/session state.
PUBLIC_QA = globals().get("_PUBLIC_QA", False) is True
if PUBLIC_QA:
    from qa_budget import PUBLIC_BUDGET
else:
    from evidence_library import Bookmarks, KINDS
    from source_catalog import CATALOG, CATEGORIES, catalog_search
    from domain_library import TARGET, SOURCES, build_directory
    from geo_batch import render_geo_tab
    from gtm_scout_tab import render_gtm_scout

@st.cache_resource(ttl=86400, max_entries=1, show_spinner=False)
def load_domain_directory():
    return build_directory()

st.set_page_config(page_title="Publisher Signal",page_icon="📡")
# Fingerprint only explicit public source files. No database, environment,
# secret, user input, cache or credential participates. The marker verifies
# deployed source bytes without spending a research request.
def source_build_id():
    files=("analyze_outreach.py","app.py","appgoblin.py","apple_lookup.py",
           "brief_cache.py","business_reports.py","case_actions.py","domain_library.py",
           "evidence_library.py","geo_batch.py","gtm_scout_core.py","gtm_scout_evidence.py",
           "gtm_scout_feed.py","gtm_scout_tab.py","multi_case_scope.py","opportunity_reasoning.py",
           "pitch.py","public_google.py","public_partner.py","publisher_context.py",
           "qa_budget.py","revenue_model.py","scout_appads.py","scout_auto.py",
           "scout_discovery.py","scout_outreach.py","scout_priority.py","scout_shared.py",
           "sec_research.py","signal_engine.py","source_catalog.py","store_disclosure.py",
           "store_review_reasoning.py","streamlit_app.py","website_research.py")
    digest=sha256()
    try:
        for name in files:
            digest.update(name.encode("utf-8")+b"\0")
            digest.update(Path(__file__).with_name(name).read_bytes()+b"\0")
    except OSError:
        return "unavailable"
    return digest.hexdigest()[:12]

st.sidebar.caption("Source build: "+source_build_id())
st.title("Publisher Signal")
st.caption("Research an app or publisher using public evidence. Drafts only.")
if PUBLIC_QA:
    st.info("Temporary public QA mode: public-source Analyze only. Private bookmarks, GTM Scout, batch geography and the configured AppGoblin key require the private workspace unlock.")
    st.caption("Public QA research starts are capped across visitors; private analyses are unchanged.")
    analysis_tab=nullcontext()
    book=None
else:
    analysis_tab,library_tab,geo_tab,gtm_tab=st.tabs(["Analyze","Evidence library","Estimated install geography (batch)","GTM Scout"])
    book=Bookmarks(os.environ.get("PUBLISHER_SIGNAL_DB", "publisher_signal.sqlite"))
with analysis_tab:
    with st.form("research"):
        target=st.text_input("Android package ID, numeric iOS App Store ID, store URL, or company name",max_chars=250,help="For an iOS bundle identifier use ios:com.example.app. Numeric IDs or App Store links work directly.")
        deep=st.checkbox("Thorough research (more public sources)",value=True,help="Search additional independent product, partner and financial sources within a fixed budget.")
        economical=st.checkbox("Reduce search requests (independent sources first)",value=True,help="Prefer official resources and earnings evidence. If a strong case is verified and no developer website was supplied, some search may be skipped; otherwise cap general search at ten requests. Uncheck for wider research.")
        refresh=st.checkbox("Refresh existing result",value=False,help="Ignore the short-lived session cache.")
        focus=st.selectbox("Recipient focus (optional)",["Not specified","Ad monetization","Product / engineering","Business / partnerships"])
        with st.expander("Optional contact context"):
            contact_name=st.text_input("Verified contact name (optional)",max_chars=80,help="Used only in this session’s draft greeting; no contact lookup, sending or shared storage.") if not PUBLIC_QA else ""
            context=st.text_input("One sentence you verified about the recipient",max_chars=220,
                                  help="Use relevant work or a recent public achievement. This field does not leave the app or get saved to the library.")
            context_url=st.text_input("Public source for that sentence",max_chars=400)
        submit=st.form_submit_button("Research")
    if submit:
        st.session_state.pop("brief",None)
        st.session_state["_analysis_contact_name"]=first_name(contact_name) if not PUBLIC_QA else ""
        try:
            with st.spinner("Finding and reading matching public articles…"):
                cache=st.session_state.setdefault("completed_briefs",{})
                revision=book.path.stat().st_mtime_ns if book is not None and book.path.is_file() else 0
                k=cache_key(target,focus,deep,economical,revision)
                cached=None if refresh else cache_get(cache,k)
                if cached is None:
                    if PUBLIC_QA:
                        # Never call a configured AppGoblin key or private bookmark lookup.
                        with PUBLIC_BUDGET.research():
                            cached=Desk().research(target,recipient_focus=focus,deep=deep,reviewed_sources=None,economical=economical,appgoblin_enabled=False)
                    else:
                        cached=Desk().research(target,recipient_focus=focus,deep=deep,reviewed_sources=book.find,economical=economical)
                    cache_put(cache,k,cached)
                st.session_state.brief=cached
                brief=st.session_state.brief
                if context.strip() and brief.get("pitch"):
                    try:
                        u=urlsplit(context_url.strip())
                        allowed=u.scheme=="https" and bool(u.hostname) and not u.username and not u.password
                    except ValueError:
                        allowed=False
                    if allowed and outreach_context_allowed(context,context_url):
                        brief["pitch"]=context.strip().rstrip(".")+"."+chr(10)*2+brief["pitch"]
                        brief["contact_context_source"]=u.geturl()
                    else:
                        brief["contact_context_missing_source"]=True
        except ValueError as error:
            st.error(str(error))
    if "brief" in st.session_state:
        r=st.session_state.brief
        if r.get("cached_brief"):st.caption("Reused a verified independent-source brief from this session (up to 15 minutes old). Select Refresh for fresh research.")
        if r["identity"]:
            i=r["identity"]
            st.subheader(i["app"])
            st.write(i["publisher"])
            if i.get("platform")=="iOS":st.caption("iOS App Store ID: "+str(i.get("store_id","")))
            if r.get("parent_company"):
                parent=r["parent_company"]
                st.write("Verified parent: "+parent["name"])
                st.link_button("Ownership evidence",parent["source"])
            st.link_button("Official store evidence",i["source"])
            for entry in i.get("website_links",[]):
                st.link_button("Store-linked "+entry["role"],entry["url"])
            if i.get("website_ads_documented"):
                st.caption("Publisher product page explicitly describes ads; active mediation remains unverified.")
            if i["ads_disclosed"]:
                st.caption("Store preview indicates ads; a current direct disclosure is not verified." if i.get("ad_disclosure_mode") in {"search preview","search preview only"} else "Store listing discloses ads. Active mediation, traffic, and placements are unverified.")
        else:
            st.warning("Could not verify the publisher from an exact store listing.")
            if r.get("appgoblin_only"):
                st.caption("AppGoblin matched the exact app ID; current store availability and publisher identity remain unverified. Confirm before outreach.")
        for err in r["errors"]:
            st.error(err)
        if r.get("search_blocked_status"):
            status=r["search_blocked_status"]
            if status==429:
                try:minutes=max(1,ceil(float(r.get("retry_after",0))/60))
                except (TypeError,ValueError,OverflowError):minutes=None
                wait=f" Allow at least {minutes} minutes before retrying broader research." if minutes else " Wait for the free service to recover before retrying."
                st.warning("Partial research: the free search provider is rate limited."+wait+" Use the verified evidence below only; a missing case study is not proof that none exists.")
            else:
                st.warning("Partial research: the general search provider is unavailable. Do not interpret missing public reports as negative evidence, and do not repeatedly retry access errors.")
        if (r.get("recommendation") or {}).get("hold_outreach"):
            rec=r["recommendation"]
            st.warning(rec["angle"]+" — "+rec["why"])
            decision=rec.get("decision") or {}
            if decision.get("validation"):st.write("**Before outreach:** "+decision["validation"])
            for j,source in enumerate(rec.get("sources") or [rec.get("source")],1):
                if isinstance(source,str) and source.startswith("https://"):
                    st.link_button(f"Evidence for this hold {j}",source)
        elif r.get("pitch"):
            rec=r["recommendation"]
            st.subheader("Best opportunity: "+rec["angle"])
            decision=rec.get("decision") or {}
            if decision:
                st.caption("Evidence strength: "+decision["evidence_strength"])
                if decision.get("current_problem"):
                    st.write("**Publisher's stated objective:** "+decision["current_problem"])
                if decision.get("test_action"):
                    st.write("**What to test:** "+decision["test_action"])
                if decision.get("validation"):
                    st.write("**How to measure it:** "+decision["validation"])
            st.write(rec["why"])
            if rec.get("selected_usp") and rec["selected_usp"]["key"]!="qualify":
                u=rec["selected_usp"]
                st.write(f"**Best-fit TapMind USP:** {u['key']}")
                st.caption(u["why"])
                st.caption("TapMind capabilities are operator-provided; no publisher performance or integration result is guaranteed.")
            st.caption(f"Strongest matched angle: {rec.get('score',0)} research points (heuristic, not a performance forecast).")
            for j,source in enumerate(rec.get("sources") or [rec["source"]],1):
                st.link_button(f"Evidence behind this opener {j}",source)
            if decision.get("competing_strategies"):
                with st.expander("Why this opportunity first?"):
                    for option in decision["competing_strategies"]:
                        st.write("**"+option["angle"]+"** · "+option["evidence"])
                        st.caption(option["reason"])
                        if option.get("source"):st.link_button("Source for "+option["angle"],option["source"])
            elif rec.get("alternatives"):
                with st.expander("Other angles considered"):
                    for option in rec["alternatives"]:
                        st.write(f"{option['angle']} ({option.get('score',0)} research points): {option['why']}")
                        if option.get("source"):st.link_button("Source for "+option["angle"],option["source"])
            st.caption("Exact ad placements are named only when a source documents them. Store ad disclosures do not prove a specific placement.")
            if r.get("contact_context_source"):
                st.link_button("Source you supplied for the contact context",r["contact_context_source"])
            if r.get("contact_context_missing_source"):
                st.caption("The contact sentence was left out because a direct public source was missing or it referenced an internal research estimate.")
            drafts=format_drafts(r,st.session_state.get("_analysis_contact_name", "") if not PUBLIC_QA else "")
            if drafts:
                st.text_area("LinkedIn opener (draft only)",drafts["linkedin"],height=120)
                if len(drafts["linkedin"])>300:
                    st.caption("Longer than 300 characters: suitable for a LinkedIn message, not a short connection note.")
                with st.expander("Email draft (copy only)"):
                    if not drafts["qualified_hypothesis"]:st.caption("Qualification draft only: confirm current inventory and eligibility before pitching.")
                    st.text_area("Email subject",drafts["subject"],height=68)
                    st.text_area("Detailed draft",drafts["email"],height=240)
        report=r.get("appgoblin")
        if report:
            st.link_button("AppGoblin app report",report["source"])
            if report["status"]=="disabled":
                st.caption("AppGoblin is disabled in public QA. Its figures did not inform this opener; unlock the private workspace to use the configured connection." if PUBLIC_QA else "AppGoblin API is not connected or enabled. Its figures did not inform this opener.")
            elif report["status"]!="ok":
                st.caption("AppGoblin did not return a complete report. " + "; ".join(report.get("errors",[])))
            summaries=report.get("summaries",{})
            for name,value in summaries.get("summary",{}).get("metrics",{}).items():
                st.write(f"{name}: {value:,.2f}" if name=="Store average rating" else f"{name}: {value:,.0f}")
            sdk=summaries.get("sdk_scan",{})
            for category,companies in sdk.get("detections",{}).items():
                st.write(f"SDK detection ({category}): " + ", ".join(companies))
            if sdk.get("detections"):
                st.caption(f"{sdk.get('ad_vendor_count',0)} distinct detected ad vendors, not a count of live SDKs. "+sdk["interpretation"])
            charts=summaries.get("charts",{})
            if charts.get("markets"):
                with st.expander("Historical chart visibility"):
                    st.caption(charts["interpretation"])
                    st.write(charts["markets"])
            weeks=summaries.get("weekly_global_estimates",{}).get("weeks")
            if weeks:
                with st.expander("AppGoblin weekly estimates"):
                    st.caption("Modeled figures, not publisher-reported traffic or revenue.")
                    st.dataframe(weeks)
                    change=trend_snapshot(weeks)
                    if change:
                        st.caption("Four complete weeks versus previous four, through "+change['through']+" (AppGoblin estimates).")
                        fields={"installs":"Installs","actives":"Weekly active users","ad_rev":"Ad revenue","iap_rev":"IAP revenue"}
                        for label,value in fields.items():
                            if change.get(label) is not None:st.write(f"{value}: {change[label]:+.0%}")
                    else:st.caption("No valid aligned eight-week window for a trend comparison.")
            geography=summaries.get("country_history",{}) or {}
            if geography.get("status")=="estimated":
                st.write("Estimated top install market: "+str(geography.get("top_country") or "Unknown"))
                if type(geography.get("share_of_comparable_tracked_country_installs_pct")) in (float,int):
                    st.caption(f"{geography['share_of_comparable_tracked_country_installs_pct']:.0f}% of installs among {geography.get('comparable_countries','?')} comparable tracked countries; not ad traffic or active users.")
        if r["identity"]:
            with st.expander("App audit: what we could verify"):
                i=r["identity"]
                st.write("Ads: disclosed in store" if i["ads_disclosed"] else "Ads: not verified")
                st.write("In-app purchases: disclosed in store" if i.get("iap_disclosed") else "In-app purchases: not verified")
                st.write("Documented ad sections: " + (", ".join(i.get("placement_evidence",[])) or "none found in the listing"))
                features=[k.replace("_"," ") for k,v in i.get("product_features",{}).items() if v]
                if features:st.write("Product evidence: "+", ".join(features))
                st.write("Listed app size: " + (i.get("listing_size") or "not available in the verified listing"))
                flags=i.get("review_keywords",[])
                if flags:
                    st.write("Performance terms surfaced in the retrieved review section: " + ", ".join(flags))
                    st.caption("Unverified review text is not a current crash, lag or ANR diagnosis. Check publisher telemetry and reproduce before citing.")
                else:
                    st.write("Review performance complaints: not verified in the retrieved listing text")
                st.caption("Active SDK usage, current mediation, ad load and placement-level eCPM require publisher confirmation.")
        with st.expander("Research coverage and possible gaps"):
            for lane,status in r.get("coverage",{}).items():
                st.write(f"{lane}: {status}")
            if r.get("research_lanes"):
                st.caption("Searches attempted: "+", ".join(r["research_lanes"]))
            st.caption("No verified source is not proof that none exists. Results are limited to the public sources returned during this bounded run.")
        if r.get("website_checks"):
            with st.expander("Website navigation: pages checked",expanded=True):
                for row in r["website_checks"]:
                    st.link_button(row["stage"]+" · "+row["role"]+" · "+row["status"],row["url"])
        st.subheader("Public evidence")
        stats=r.get("article_check",{})
        if stats.get("attempted"):
            st.caption(f"{stats['read']} of {stats['attempted']} selected articles read · {stats['matched']} matched with usable evidence. Search previews do not support claims.")
            with st.expander("Article checks"):
                for result in r.get("article_results",[]):
                    st.link_button(result["status"],result["url"])
        else:
            direct_verified=any(x.get("read_mode") in {"page text","article extract"} and not x.get("context_only") for x in r["evidence"])
            if direct_verified:st.caption("Verified direct public evidence is shown below. No additional general-search article batch was needed or selected.")
            else:st.caption("No relevant article was selected to read. The draft may use other labeled evidence.")
        for item in r["evidence"]:
            st.link_button(item["title"], item["source"])
            st.caption(f"{item['kind']} · {item['scope']} · {item.get('read_mode','search preview')} · published {item['date'] or 'date not confirmed'}")
        if not r["evidence"]:
            if stats.get("read",0)>0:
                st.caption("Articles were found and read, but none passed the evidence check. See Article checks. Other available evidence may still inform the opener.")
            else:
                st.caption("No matching public article surfaced in this search. Other available evidence may still inform the opener.")
        st.caption(f"{r.get('search_rpc_calls',r['searches'])} general search service requests · {r.get('google_public_calls',0)} Google public reads · {r.get('sec_calls',0)} SEC reads · {(r.get('appgoblin') or {}).get('calls',0)} AppGoblin calls · {r['elapsed_sec']} s")
        if r["identity"]:
            cat=catalog_matches(r["identity"]["app"],r["identity"]["publisher"])
            if cat:
                with st.expander("Matching links from the evidence library"):
                    for category,name,url,scope,tag in cat:
                        st.link_button(name,url)
                        st.caption(scope)
            saved=book.find(r["identity"]["publisher"]) if book is not None else []
            if saved:
                st.subheader("Your reviewed source links")
                for item in saved:
                    st.link_button(item["title"],item["url"])
                    st.caption(f"{item['kind']} · reviewed {item['reviewed']} · {item['note']}")
if not PUBLIC_QA:
    with library_tab:
        with st.expander("Publisher domain directory"):
            st.caption("All eligible domains from available public seller feeds. These are declared publisher domains, not verified app owners, active integrations, or evidence for a pitch. No publisher sites are crawled.")
            if st.button("Load publisher domains"):
                try:
                    with st.spinner("Reading the official seller feeds. The first load may take a minute…"):
                        snapshot = load_domain_directory()
                    prior = st.session_state.get("domain_snapshot")
                    if snapshot.total and (not snapshot.failed or not prior or snapshot.total >= prior.total):
                        st.session_state["domain_snapshot"] = snapshot
                    else:
                        st.warning("Incomplete refresh. The previous directory was kept if available.")
                except (OSError, ValueError):
                    st.warning("The directory could not be refreshed. Any previous result was kept.")
            snapshot = st.session_state.get("domain_snapshot")
            if snapshot:
                st.write(f"**{snapshot.total:,} distinct domains** from {len(snapshot.counts)} available feeds")
                st.caption(f"Snapshot: {snapshot.checked}. Goal: {TARGET:,} distinct domains. No results are hidden behind a fixed cap.")
                if snapshot.failed:
                    st.warning("Unavailable feeds: " + ", ".join(snapshot.failed))
                feed = st.selectbox("Filter by declared seller feed", ("All feeds", *SOURCES))
                term = st.text_input("Search publisher domains", max_chars=100).strip().casefold()
                source = "" if feed == "All feeds" else feed
                matches, _ = snapshot.query(term, source, only_count=True)
                st.caption(f"{matches:,} matches")
                if matches:
                    pages = (matches + 99) // 100
                    page = st.number_input("Domain page", min_value=1, max_value=pages, step=1, key=f"domain-page:{feed}:{term}")
                    _, rows = snapshot.query(term, source, page=page)
                    st.dataframe([{"Domain": d, "Listed by": refs} for d, refs in rows],
                                 hide_index=True, width="stretch")
                with st.expander("Sources and coverage"):
                    for name, url in SOURCES.items():
                        total = snapshot.counts.get(name)
                        st.link_button(f"{name} · {f'{total:,} domains' if total is not None else 'unavailable'}", url)
                    st.caption("Source counts overlap. Some publishers do not disclose a domain. A Google entry may describe an app or a website.")
        st.subheader("Reviewed public sources")
        st.caption("Publisher case studies, app monetization, measurement, funding, technical references and public LinkedIn links. Links only; the app does not scrape LinkedIn or copy articles.")
        category=st.selectbox("Source topic",("All topics",*CATEGORIES))
        source_query=st.text_input("Search the source catalog",max_chars=150)
        visible=catalog_search(source_query,category)
        st.caption(f"{len(visible)} of {len(CATALOG)} catalog links")
        for group in CATEGORIES:
            entries=[row for row in visible if row[0]==group]
            if entries:
                with st.expander(f"{group} ({len(entries)})",expanded=category==group):
                    for _,name,url,purpose,tag in entries:
                        st.link_button(name,url)
                        st.caption(purpose)
        st.caption("Analyze still runs live web research outside this catalog. Bookmarks below are your private notes, separate from the catalog.")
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



    with geo_tab:
        render_geo_tab(st)


    with gtm_tab:
        render_gtm_scout(st)
