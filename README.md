# Publisher Signal

Research-first Streamlit workspace for publisher-side ad monetization. Publisher Signal researches an app and explains the most relevant monetization opportunity. GTM Scout discovers and tracks potential leads, then hands them to the same research workflow. The system prepares drafts only; it never sends outreach.

## Quick start

[Open Publisher Signal](https://archanaov-publisher-signal.streamlit.app/).

**Analyze an app**

1. Enter the Android package ID, numeric iOS App Store ID, `ios:bundle.id`, store URL or publisher name. Exact store IDs are best.
2. Click **Research**. Leave thorough research on for the most complete bounded search. Efficient mode reduces calls; a partial result is possible.
3. Read the best opportunity and why it outranks alternatives. Check the evidence and what to validate.
4. Copy the short LinkedIn or longer email draft. The email includes a concrete test measure when supported; historical evidence does not establish that formats still run. Add an optional known contact and role in the private workspace.

**Find and work a lead**

1. Unlock the private workspace and open **GTM Scout**. Use **Run now** when shared scanning is configured and due; otherwise the UI identifies the required runner.
2. Select a lead and click **Research**. If it is not yet qualified, verify the exact ad-supported app and audience (confirmed DAU >5,000 or exact recent AppGoblin-estimated MAU >7,000; not interchangeable).
3. Review the app-specific opportunity and proof, then copy the draft. Use **Mark done** after outreach or put an existing discussion on hold; known exact app-to-owner links also prevent duplicate outreach across a publisher’s other apps.

**How to interpret a result**

- A current, exact product/issuer source can establish a verified fact. Historical results explain a past experiment, not current pain or partner status. Category-based opportunities are hypotheses to validate.
- The engine compares opportunities and the relevant TapMind capability; it does not assume AdMob is the live stack. No advertisements, shutdown, uncertain identity or other disqualifying evidence may produce a hold rather than a draft.
- A sellers.json declaration or app-ads.txt authorization is not proof of active mediation, impressions, relationship start date or spend. A named future appointment is a research lead, not a contact-ready draft: confirm the actual start and current role.
- Competing documented ad formats are compared separately: a banner geometry experiment is not a geographic market signal, and a rewarded-ad experiment has reward economics and engagement guardrails.
- Public search ranking, source availability and free quotas limit coverage. An unverified preview is not evidence. Read the coverage panel before treating any result as complete.

## Run locally

Requires Python 3.10+ and an internet connection. Install dependencies once: `python -m pip install -r requirements.txt`. Then start: `python -m streamlit run app.py --server.address 127.0.0.1`.

The default external search path uses bounded public-source requests and [Parallel MCP](https://docs.parallel.ai/integrations/mcp/quickstart). It has no paid fallback. Efficient mode limits general search-service requests to 10; thorough research without efficient mode is bounded at 15. Exact store, direct publisher and partner reads have separate bounds. A provider cooldown stops further calls; previously read evidence remains labeled.

During development the hosted public QA route exposes **public-source Analyze only**, with a capped research allowance. Scout, personal contact fields, private bookmarks, batch uploads and configured AppGoblin secrets remain protected. See the private-runner documentation for Scout configuration and operational limitations.

## Optional AppGoblin

Off by default. The app links to the exact app's public report; this link does not supply data to the engine. The optional API adapter is not live validated. It must remain off unless the operator confirms their own personal free plan and intended use are allowed. It only calls documented app-level reads. It stops on payment, authorization or quota errors. No key is included in this package. When validating privately, configure the key via an environment secret, never by committing it or pasting it in chat. AppGoblin estimates are not analytics; SDK detections are not active mediation.

## Verification

`python -m unittest -v` runs guardrail tests. The Streamlit form was live-tested with CallApp, Fugo, X-FLOW, and Orbital Nine Games. Three produced differentiated pitches and Orbital Nine correctly stayed at qualification. CallApp was retested after adding the library. One run does not establish general source recall. Historical case studies do not prove a current partner relationship or a current problem. Acquisition outcomes are not ad-monetization outcomes. No provider output is sent to prospects.

## Evidence library

The library includes links to partner-run resource hubs (not a crawl allowlist). Independently reviewed direct article links and short original notes can be saved and searched by publisher, app, or market. Saved links also appear next to matching research briefs. The anonymous search tool is live only: snippets and previous results are not copied into the bookmark database. The app does not download publisher libraries, schedule a crawler, or copy article text. The local bookmark database is ignored by Git and must be backed up separately if used.

### Private access on Render Free
Deploy this repo as a **Docker** web service on **Free**, without a payment method. Use Render's default TCP health check and HTTPS endpoint. Set a privately generated bcrypt hash (cost 12–14) as the secret environment variable `PUBLISHER_SIGNAL_PASSWORD_HASH`. Use the separate app username `archana`; never reuse or commit your GitHub password. Startup refuses to expose the app if the hash is missing. Caddy protects both the page and WebSocket; Streamlit listens only on localhost. Keep AppGoblin off unless you have separately verified free access and permissions. Render Free sleeps and may discard the bookmark database: use **Evidence library → Back up or restore your links** after making changes.

### Publisher domain directory

Open **Evidence library → Publisher domain directory → Load publisher domains**.
The directory imports publicly declared, non-confidential `PUBLISHER` domains from
six named seller feeds, normalizes registrable domains using the Public Suffix
List, and deduplicates into a temporary SQLite snapshot. All eligible rows are
searchable in pages of 100; no seller IDs, account names, source files, personal
details, or site content are retained. The snapshot is cached for 24 hours per
process and can be rebuilt after a restart. The first load depends on the feeds'
availability and render time. A declaration is not evidence of live ad traffic,
an app-to-domain match, or a current integration. The directory does not change
publisher openers or replace independent source verification.

### Read the article before making the claim

Analyze searches for public partner and publisher articles on demand, outside the
reviewed library. It then requests text for up to three selected article URLs
through the free unauthenticated Parallel MCP service. The app tries one matched
reviewed case link when available. No paid fallback is enabled. Search snippets
by themselves are shown as leads and cannot drive source-specific claims.
The article must contain the app or publisher and a relevant outcome. A title
match alone is insufficient; inaccessible or mismatched pages are shown in
**Article checks**. Article text is processed transiently and is not saved to
the library or shown in full. Citations retain scope and dates when available.
Old partner results are historical, not a current problem or performance promise.


### Business reports and company context

An additional bounded search lane looks for recent earnings releases, quarterly
results and regulatory filings of the verified publisher. The engine checks the
issuer name, report period and source, then reads up to three selected documents
within the existing five-call research budget. A search-only result cannot drive
a claim. Verified report context is scoped to the issuer, not the individual app,
and may strengthen the ad-monetization opener alongside store and AppGoblin
evidence. Older reports and unmatched companies do not get promoted. No bulk
collection, account upgrades, or paid fallback is enabled.


### Adaptive source research

If a first pass does not generate usable commercial evidence, the engine may
make a bounded deeper pass (maximum eight search/read calls; at most one
ownership proof read and two article read batches). Company ownership requires
explicit source text from an SEC filing or verified official company website.
Only then may the parent company's consolidated reports influence a pitch,
with separate ownership and report citations. Publisher/partner news must
document a concrete advertising development. The search provider's HTTP 429
opens a circuit breaker. All these reads remain on-demand, not bulk crawling.


International issuer research separates searches for interim and annual reports
from generic ad-tech case studies. It recognizes HKEX disclosures and exact
game lifecycle statements, treats acquisition/marketing costs as different
from ad revenue, and rejects similarly named sequels. An immersive game may
prefer free-player ad yield over a generic SDK opener. The coverage display
shows which kinds of evidence were verified and which remain unverified.

### LinkedIn opener ranking
For each exact app ID, available AppGoblin metrics are assessed alongside independently researched case studies, issuer reports, industry news and store signals. The strongest substantiated angle becomes a short LinkedIn draft; the other scored angles and supporting sources remain available. Continuing installs, modeled ad/IAP share, complete-week change in revenue vs active users, chart history and SDK detections are distinct signals, not proof of live mediation, publisher revenue or causality. A longer draft is also available. No extra provider routes were added.

### Match the TapMind capability separately
The engine compares estimated active audience versus recent installs (not a retention cohort), exact product mechanics and store release notes, the revenue mix and source-specific reports. It then ranks opportunity-specific TapMind capabilities: conditional AdMob/MAX/LevelPlay integration, the lightweight AdMob adapter, regional demand, finance advertiser verticals, balanced auction demand, IAP protection and performance-focused integration. Multiple mediation detections cannot establish the active platform. The selected proposition and caveats are visible separately. Operator-supplied product claims are not guaranteed publisher outcomes.

### Private batch estimated install geography
The passphrase-gated batch tab uses the already configured, explicitly approved AppGoblin free key for the documented country-metrics-history endpoint only. Upload a one-column CSV or list; the job deduplicates requests and preserves input row order, paces requests, stops on quota/auth/network errors, and exports the top observed country by four complete weeks of estimated installs. It never labels estimates as active users or ad impressions, never treats missing data as zero, and flags ambiguous numeric IDs. Each unique ID is atomically checkpointed before requesting and after summarizing. Run a maximum of 50 new IDs per chunk and download the CSV after each chunk. Reconnecting to the same server restores the last batch; a server restart may erase local checkpoints. Restore only a current CSV downloaded after the last executed chunk, with no later unrecorded calls. Uncertain in-flight IDs are never retried automatically. The local private database defaults outside the repository at `~/.publisher_signal_private/geo.sqlite3` (or an operator-configured `GEO_CHECKPOINT_DB` outside the checkout); never commit this file or private input/output CSVs.

Current app availability is a separate safety check: an explicit REMOVED status or historical listing without current activity evidence prompts qualification rather than a monetization pitch. Exact product mechanics and read LiveOps case evidence can outrank general ad yield, without claiming IAP outcomes as advertising outcomes.

### iOS and thorough research

Analyze accepts a numeric Apple App Store ID (`1195621598`), `id1195621598`, an official `apps.apple.com` / `itunes.apple.com` app URL, or an explicitly typed iOS bundle ID (`ios:com.example.app`). Numeric IDs must be exact (not spreadsheet scientific notation). An Apple metadata lookup verifies the precise app and seller, and resolves a bundle to its numeric store ID before AppGoblin is called. Apple does not universally disclose ad support or in-app purchases in its lookup metadata; missing disclosures remain unknown. The Google Play path is unchanged. [Apple Lookup API examples](https://developer.apple.com/library/archive/documentation/AudioVideo/Conceptual/iTuneSearchAPI/LookupExamples.html).

Thorough research is on by default in Analyze. It independently searches publisher-owned sites, parent ownership, current financial/interim reports, ad-tech partner archives, regional-language and industry stories, and reviewed matching bookmarks. It can read more candidate articles even if an earlier case already matched, then rank all verified evidence with AppGoblin. Maximum 15 web-research calls and 12 candidate article reads per analysis (ownership checks and exact store checks are separately bounded); rate-limit responses stop further provider calls. The compact mode retains the original lower budget. Individual requests may fail; the coverage panel and article checks show what was and was not verified. No search can guarantee coverage of every public website. No paid provider, bulk LinkedIn scraping, or new credentials are required. AppGoblin's existing free-approval configuration remains unchanged.

### Store-first website research

For an exact bundle/App Store ID, Analyze first opens the exact official store listing (Apple's exact-ID metadata also supplies the verified developer URL when available). It extracts the actual linked Developer Website, App Support, and Privacy Policy addresses. It reads the best available developer link(s) first, then follows relevant navigation links **within that same publisher site**, prioritizing app/product pages, advertising, newsroom, and investor pages. It may read a store-linked privacy/support page when the website is missing but never treats a shared legal-service domain as the company's website or infers live ads from privacy language. No guessed URLs or broad crawling. Up to one direct store read plus two website batches (six pages max), separately counted from the bounded external article search. Direct website failures are shown and do not stop other sources. App-specific documented placements or free-ad-funded product features can change the opener and are cited separately from store and modeled data. The external reports, partner case studies, AppGoblin and alternate research remain enabled; this is a new first-party lane, not a replacement.
