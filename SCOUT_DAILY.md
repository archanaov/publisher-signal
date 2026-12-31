# Scout daily opportunity feed (private)

The default GTM Scout tab is an opportunity feed, not a BA questionnaire. New declarations, recent official Apple release/rank movement, employer-linked hiring and reviewed first-party RSS announcements are separate evidence categories. The prior BA workflow remains under Advanced BA qualification. All 23 competitors are candidate entries, not comprehensive coverage. Four endpoint mappings are backed by first-party documentation. Other namespaces/URLs are secondary or unverified and remain disabled. Enable only after permitted use, exact ad-system domain and URL are reviewed; runtime robots and complete-response validation still apply.

- Sellers.json rows become domain-level research leads, not new app or integration claims. First valid read establishes baseline; two comparable valid absences needed for removal. Confidential, intermediary and BOTH rows never create publisher alerts. Feed truncation, malformed/empty data, changed endpoint, large contraction, DNS/HTTP/robots refusal or size cap preserves previous baseline. No raw seller IDs/names retained; exact pair hashes derived from system domain + seller ID.
- App authorization evidence requires precise store link, verified developer site and exact pair match in that domain's app-ads file. The domain file can cover multiple apps; live spend, active mediation, onboarding date and current partnership unknown. Android requires verified exact store input (from Analyze or approved watchlist); no universal app enumeration.
- Apple chart changes not traffic. Fresh exact metadata supports release dates. Current opening is not incumbent; dated official announcement may document named role as of publication, not current employment; no LinkedIn scraping. News and jobs require reviewed sources and official company-to-board linkage.
- Rolling 300 HTTP-attempt global ledger (existing charges preserved), 60-attempt per-run and 30-attempt per-host rolling caps (including robots/failures), 4-second per-host pacing, 32MB seller response cap, 300k total /30k eligible records per feed, bounded card and join attempt counts. Huge Google or other feeds may exceed bounds and remain unmonitored. Seller checks reserve last 10 attempts for auxiliary lanes. 23 endpoints could require 46 requests even before joins or news; due jobs may be deferred. Failure or in-flight source not automatically retried for 24 hours.
- Private SQLite migration preserves original V2 runs, evidence, reviews and budget. Restore legacy checkpoint into empty DB only. Download private backups; Streamlit host storage may disappear.
- External sole worker, no simultaneous hosted checks. Exact command (dependencies installed):

    python -m gtm_scout_feed --db /path/to/current-private.sqlite --run --current-ledger --checkpoint /path/to/new-checkpoint.sqlite --dashboard-feed /path/to/new-dashboard.json

  Use absolute private paths, unused output names and only one active network runner. Upload the private JSON in authenticated GTM Scout > Import latest private daily opportunity feed. It merges cards and rolling ledger without overwriting prior BA records/config/snapshots, rejects older exports, deduplicates repeats and disables hosted network scans while the external runner owns the ledger. No automatic host sync demonstrated. Streamlit can sleep during independent daily worker run.
- Scheduler invokes bounded CLI once daily in private durable environment after confirming latest single-owner ledger. No GitHub Actions, background keep-alive, paid provider or credential changes. Never commit private SQLite, JSON, inputs, credentials or test output.

To initialize reviewed private sources from the current personal checkpoint without any network request, run:

    python -m gtm_scout_feed --db /path/to/current-private.sqlite --configure-reviewed --current-ledger --checkpoint /path/to/initial-private.sqlite --dashboard-feed /path/to/initial-dashboard.json

This enables only three exact documented InMobi, PubMatic and Index Exchange source mappings for future runtime preflight, defers Google (size), and does not retrieve data or consume a request. The 20 other candidates are not automatically enabled. No repository state is changed.

Primary dashboard opportunity gate: generic chart/release and unresolved seller domains remain in the unqualified archive. Only verified exact app authorization, chart/release plus recently verified app-level advertising evidence, verified company-linked ad monetization hiring, or recent official commercial-ad news/appointments qualify as primary opportunities. This is an evidence gate, not a category or brand blacklist. App evidence is dated and does not establish live programmatic spend.

Daily feed workflow: **Mark done** archives an individual evidence-backed lead; **Undo** returns it to the eligible feed if still fresh. The completed record persists across repeated/new imports; retain the private SQLite checkpoint for host restarts. **Research** invokes the bounded Analyze workflow for the selected exact app ID (or a verified company query); if app identity or opportunity cannot be verified, no unsupported opener is shown. It does not run Scout discovery. **Run today** checks due sources only if this is the sole verified current local ledger. In external-owner mode it records a private pending request, not a second scanner invocation. Download the request JSON and pass to the authoritative runner:

    python -m gtm_scout_feed --db /path/to/current-private.sqlite --run-request /path/to/scout-run-request.json --current-ledger --checkpoint /path/to/new-checkpoint.sqlite --dashboard-feed /path/to/new-dashboard.json

Import the resulting private dashboard feed. A later actual check (not merely a newer export) resolves the pending request; a check may still defer sources under existing due-date/rolling limits. There is no automatic hosted-to-private handoff; no network call is attempted by the external-mode button.

Generic discovery reads one due, explicitly reviewed RSS feed per run, up to three matching dated articles and three exact linked store listings; the article must name the app and store must independently disclose advertising, or prior exact iOS store-linked ad evidence must be current. Unknown DAU and modeled MAU are not interchangeable. Qualification requires confirmed DAU strictly >5000 OR exact recent AppGoblin estimated MAU strictly >7000 plus known eligible ad inventory and geography; web pageviews retain separate 500K minimum. No automatic source enablement or job-hire inference. Configure exclusions privately and synchronize the same runner configuration before externally managed scans. New evidence for already-contacted or completed publishers is separated from new leads. Source limits never increase AppGoblin/other provider quotas.

Shared mode (requires a separately provisioned, private and explicitly activated Scout database): set SCOUT_SHARED_REQUIRED="1", SCOUT_SHARED_URL to the dedicated project HTTPS URL and SCOUT_SHARED_SECRET to that project's server-only secret in secure Streamlit Secrets and the authorized scheduled worker environment. No secrets or private records belong in GitHub. Deploy code before setting secrets, disable the old SQLite scanner before importing the sanitized current Scout checkpoint and rolling timestamps, test anonymous denial and fenced competing worker claims, and only activate when the old worker is paused and migration verified. Shared mode never falls back to a local network scanner. The button **Run now** uses a shared fenced lease and database precharge before each attempt. The scheduled command is python -m scout_shared --run. No manual file exchange after verified cutover. Remote service outage or quota/lease denial fails closed. All source restrictions and provider quotas still apply. Only authorized Scout state (not legacy BA records or contacts) is persisted in the shared schema. Previously completed and suppressed publishers stay private.

### Unattended shared worker

With the same dedicated Scout service configured securely in the private runner,
run `python -m scout_shared --run` once daily independently of Streamlit. Do not
schedule a second SQLite scanner. It reports only scan status and research
count/status, not publisher records. A partial scan exits nonzero and does not
start automatic research.

For an explicitly authorized daily research pilot, `python -m scout_shared --run --qualify`
also uses the existing shared automatic shortlist ledger (maximum two starts
rolling 24 hours, across hosted and scheduled runs combined; including failed
starts). Provide separately authorized recurring-free AppGoblin configuration
only through a secure server environment. Without it the scan still runs but
research is skipped; never substitute a paid or trial key. A lost/contended
reservation stops the automatic stage, with no retry or local ledger fallback.
Use a private durable reviewed-library path if supplied. No email is sent.
Do not assume a scheduled worker is activated until it successfully authenticates
and a real due check is recorded in shared state.
