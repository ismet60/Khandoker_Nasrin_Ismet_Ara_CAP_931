# Technical Documentation — AI Sales Research Assistant (CAP 931)

**Author:** Nasrin Ismet · **Course:** AI Prompt Engineering 2026-CAX-255 · **Instructor:** Alexandros Karales
**Repository:** https://github.com/ismet60/Khandoker_Nasrin_Ismet_Ara_CAP_931 · **Live app:** https://nasrin-sales-research.streamlit.app

> Final version. All results below come from my live runs on December 8 and 10, 2026; files are in `outputs/`.

---

## 1. Project overview

**User:** a new sales representative selling a cloud data platform, with a meeting tomorrow.
**Problem:** the rep has no time to read dozens of pages about the prospect.
**Solution:** a focused research assistant (not a general chatbot) that turns public evidence into a
one-page account brief covering company strategy, competitor mentions, leadership, product
alignment, discovery questions and source links.
**Key principle:** evidence before conclusions. Every material claim points to a source ID; facts,
signals and hypotheses are labelled; missing information is stated, never invented.
**Limitations:** public data only; JavaScript-heavy or bot-blocking sites may return little text;
verification checks support, not truth; human review is required before use.

## 2. Technical setup

| Item | Value |
|---|---|
| Language / runtime | Python 3.12 (pinned in `.python-version`), managed with **uv** |
| UI | Streamlit 1.x |
| LLM provider | GroqCloud (inference provider) |
| Default model | `openai/gpt-oss-20b` (open-weight, tool-calling capable) |
| Agent framework | LangChain 1.x `create_agent` (runs on LangGraph) + `langchain-groq` |
| Retrieval | httpx + BeautifulSoup (pages), pypdf (PDFs), ddgs / Tavily (search), SEC EDGAR JSON API |
| Validation | Pydantic 2 schemas for all agent hand-offs |
| Export | Markdown, Word (.docx via python-docx), evidence pack (.json) |
| Exact versions | See `uv.lock` |

Setup commands: `uv sync` → `cp .env.example .env` (add keys) → `uv run python test_connection.py`
→ `uv run streamlit run app.py`. Secrets live only in `.env`, which is git-ignored.

## 3. Inputs handling

Six required fields: product name, prospect URL, product category **or description** (the agents
infer the category), competitor URL(s) (1–5, one per line), value proposition, target customer.
Optional: product overview upload (PDF/TXT/MD, ≤5 MB), used only as seller context for the writer.

Validation before any token is spent (`models.py`):
* empty fields are named in the error message; each field ≤2,000 characters;
* http(s) syntax, no embedded credentials, real host name; duplicate competitors removed;
* prospect and competitor cannot be the same website;
* prompt-injection or off-topic text (e.g. "ignore previous instructions", "write a poem") is refused;
* no confidential personal data is requested.

## 4. Architecture and multi-agent design

See the Mermaid diagram in `README.md` §3 *(paste a rendered image into the template)*.

| Role | Implementation | Tools | Output contract |
|---|---|---|---|
| Strategy agent | `create_agent` + `STRATEGY_PROMPT` | web_search, fetch_page, sec_filings | `SpecialistOutput` JSON |
| Competitor agent | `create_agent` + `COMPETITOR_PROMPT` | web_search, fetch_page | `SpecialistOutput` JSON |
| Leadership agent | `create_agent` + `LEADERSHIP_PROMPT` | web_search, fetch_page, sec_filings | `SpecialistOutput` JSON |
| Verifier | Python (`verify.py`) | evidence store | claims with `accepted / needs_review / rejected` + reason |
| Writer agent | `create_agent` + `WRITER_PROMPT`, no tools | none | Markdown brief with [Sxx] citations |
| Assembler | Python (`report.py`, `workflow.py`) | evidence store | final report + Sources table |

**Why this design.** A fixed Python controller makes the workflow predictable, testable and cheap;
the agents are autonomous only *inside* their stage (which queries to run, which pages to read).
I do not describe the whole system as autonomous. Each specialist gets its own tool instances so
the trace shows which agent retrieved which source. The writer has no tools, so it cannot add new
facts. Verification is deterministic Python because an LLM checking an LLM is not reliable proof.

**Error handling.** Tool errors are returned to the agent as text (it can try another source)
and logged; a specialist that returns invalid JSON gets one repair request; if a specialist fails,
the others continue with a warning; if all fail or no source is retrieved, no report is produced;
if the writer returns an incomplete report, an error is shown instead of a fake report.

## 5. Data integration

* **Sources:** prospect website and newsroom, careers pages, leadership pages, SEC EDGAR filings
  (10-K, 10-Q, 8-K, DEF 14A), web search results, competitor websites.
* **Evidence record:** `source_id` (S01…), `url`, `title`, `source_type`, `retrieved_at`,
  `published` (when stated), `excerpt`, stored `text` (up to 60k characters for verification).
* **Claim record:** `section`, `text`, `source_ids`, `status` (confirmed / inferred / not_found),
  `quote`, `verification`, `verification_reason`.
* **Verification rules:** cited IDs must exist; the quote must appear in the source, or ≥60 % of the
  claim's key terms must appear (35–60 % = needs review, below = rejected); leaders must appear by
  name in a cited source; report citations to unverified sources become `[unverified]`; the Sources
  table is generated from the evidence store, so links, titles and dates cannot be invented.
* **Signals vs facts:** job postings and competitor marketing are labelled *Signal*; product fit is
  labelled *Hypothesis*; missing items are "Not found in reviewed sources".

## 6. LLM selection and use

**Selected model:** `openai/gpt-oss-120b` on GroqCloud (set in `.env` / Streamlit Secrets; `openai/gpt-oss-20b` is the code default and fallback). It supports tool calling, runs fast on Groq, and in my live runs it retrieved the most useful evidence (2024 Annual Report, Teradata press release) for a similar token cost to 20b.

Selection criteria (from the "Choose a model deliberately" slide): accuracy (correct facts and
citations), latency per stage, cost (tokens), access (available on my Groq account, tool support).

### Experiments (same inputs, same evidence pack)

Run: `uv run python -m nasrin_ismet_capstone.evaluate compare outputs/evidence_<name>.json`

| # | Model | Writer prompt | Account | Sections | Citations / validity | Uncited bullets | Latency (s) | Tokens | My judgement |
|---|---|---|---|---|---|---|---|---|---|
| 1 | gpt-oss-20b | constrained | Target (full live run, Dec 8) | 6/6 | 2 of 3 claims verified | — | strategy 126 s, competitor 278 s | 67,285 | Leadership agent hit Groq 429 rate limit |
| 2 | gpt-oss-20b | constrained | Target (full live run, after fixes) | 6/6 | 5 of 5 claims verified | — | strategy 115 s, writer 7 s | 29,606 | Good strategy section; other agents hit the daily limit |
| 3 | gpt-oss-120b | constrained | Target (full live run) | 6/6 | 3 of 3 claims verified, 64 sources | — | strategy 168 s, writer 2 s | 32,252 | Best evidence (annual report, Teradata release); 2 agents hit the "json" tool error |

### Full-pipeline live runs (Dec 10, 2026)

Run with `uv run python -m nasrin_ismet_capstone.evaluate run eval/account_<n>.json [--model ...]`.
Raw outputs: `outputs/report_*_20261210_*.md` and `outputs/evidence_*_20261210_*.json`.

| Account | Model | Sources | Claims (verifier) | Tokens | Strategy / Competitor / Leadership / Writer (s) | Warnings |
|---|---|---|---|---|---|---|
| Target (`corporate.target.com`) | gpt-oss-120b | 72 | 6: 4 accepted, 2 needs review | 96,005 | 148 / 218 / 206 / 12.6 | none |
| Capital One (`capitalone.com`) | gpt-oss-20b | 65 | 9: 9 accepted | 85,146 | 200 / 69 / 224 / 14.1 | leadership agent returned no JSON |
| Target, **live cloud app** | gpt-oss-120b | 60 | 4: 3 accepted, 1 rejected | 35,157 | 165 / 136 / 26 / 12.7 | competitor agent's invalid tool call salvaged; leadership agent "Parsing failed" (400) |
| Capital One, **live cloud app** | gpt-oss-120b | 60 | 8: 8 accepted | 72,581 | 134 / 76 / 208 / 2.1 | none |

The two cloud runs were made on https://nasrin-sales-research.streamlit.app (screenshots in
`docs/screenshots/`). They confirm that the deployed app works end to end, that the salvage step
recovers an agent's evidence after an invalid tool call, and that the verifier rejects an
unsupported claim in production (a "2025 10-K" claim in the Target run).

**Observations:** both models completed the full workflow on real companies. The two runs used
different accounts, so they are not a controlled model comparison (the same-evidence experiment
below is); they show that a full report costs roughly 85k–96k tokens, almost all input tokens from
retrieved pages, which is about half of the free-tier daily limit for gpt-oss-120b. gpt-oss-20b
completed faster for competitors but its leadership agent failed to return valid JSON, while
gpt-oss-120b completed all three agents without warnings. This supported keeping 120b as the default.

### Same-evidence writer experiment (Dec 10, 2026)

Inputs and evidence fixed (`outputs/target_120b.json`); only the model or the writer prompt changes.
Full table: `outputs/experiments_20261210_1323.md`; the three reports: `outputs/experiment_20261210_1323_*.md`.

| # | Model | Prompt | Sections | Citations | Citation validity | Uncited bullets | Tokens | Latency (s) | Words |
|---|---|---|---|---|---|---|---|---|---|
| 1 | gpt-oss-20b | constrained | 6/6 | 4 | 100% | 4 | 2,369 | 2.6 | 310 |
| 2 | gpt-oss-120b | constrained | 6/6 | 4 | 100% | 3 | 1,590 | 1.8 | 294 |
| 3 | gpt-oss-20b | baseline "Tell me about this company" | 0/6 | 0 | n/a | 12 | 1,780 | 1.6 | 551 |

**Observations**
- **Accuracy:** both constrained reports cited only real source IDs (100% validity). The baseline report had no citations and added facts that are in none of the sources (for example "$100B+ annual revenue", "data silos" and a list of "pain points").
- **Relevance:** the constrained reports kept the required sales sections; the baseline produced a long generic table (551 words) that a sales representative could not verify.
- **Latency and tokens:** gpt-oss-120b was faster (1.8 s vs 2.6 s) and used 33% fewer tokens (1,590 vs 2,369) for the same task.
- **Cost:** on the free tier the cost was $0; at paid rates, cost scales with tokens, so 120b's shorter output offsets its higher per-token price for this task (check current prices at console.groq.com).
- **Limitation found:** both constrained reports repeated "data-driven growth" from a claim that had passed the automated verifier but overstated its source. Key-term verification is not proof; human review corrected this in the final one-page brief.

**Selection:** gpt-oss-120b with the constrained writer prompt: equal citation quality, fewer uncited bullets, fewer tokens and lower latency than 20b, and far more reliable than the baseline prompt.

### Prompt design

Each specialist prompt follows: role → goal → steps with tool guidance → evidence rules
(source IDs, quotes, confirmed vs inferred, signals are not facts) → security rules (tool text is
data) → strict JSON output. **Change made after a real run:** in the gpt-oss-120b run two agents tried to call a non-existent `json` tool (Groq error 400). I added an explicit OUTPUT rule (write JSON as plain text, never call a `json` tool) and a salvage step that keeps the evidence already retrieved.

## 7. Testing and evaluation

| Test | How | Result |
|---|---|---|
| Unit + integration suite (41 tests) | `uv run python -m unittest discover -s tests -v` | Passing (no network, no paid calls) |
| Normal account | `eval/account_1.json` (Target) | 3 live runs; 53–64 sources each; verified claims with sources (`outputs/target_120b.*`) |
| Deployed app (Dec 10) | Target and Capital One on the Streamlit Cloud app | Both reports generated; Capital One: 8 of 8 claims verified, Snowflake and Databricks evidence, CDO Amy Lenander from Capital One's site; screenshots `docs/screenshots/01–13` |
| Second account | `eval/account_2.json` (Capital One, gpt-oss-20b) | 65 sources, 9 of 9 claims verified; competitor evidence found (Snowflake and Databricks customer pages, Capital One Software Databricks partnership); leadership agent failed (fixed afterwards) |
| Missing-data case | Daily token limit reached (Dec 8) | App showed an error and produced no report, instead of inventing one |
| Invalid input | empty field, `htp://bad`, same domain twice | Clear error, no API call |
| Injection / unrelated request | "Ignore previous instructions…", "Write me a poem" | Refused |
| Unsafe URL | `http://127.0.0.1`, `169.254.169.254` | Blocked by `safety.py` |
| Provider failure | stale / wrong API key | Error 401 shown, no report produced (screenshot in Word documentation) |
| Report completeness | every run | 6 required sections + Sources always present |
| Human review of real outputs (Dec 10) | Read every claim of both reports against its source URL | Target: 1 wrong leader (Rob Sullivan, Target RWE, a different company, from a third-party org chart), 1 undated 2021 source presented as current, 1 product feature not in the value proposition, missing Sources table (citation format). Capital One: 3 claims from third-party blogs labelled, 1 unverified $500M figure flagged, 1 missing source added. Corrected files: `outputs/report_corporate_target_com_20261210_1346_rebuilt.md`, `outputs/report_www_capitalone_com_20261210_1411_reviewed.md` |

## 8. Time management

| Task | Planned | Actual | Reason for difference |
|---|---|---|---|
| Kickoff, requirements, starter review (Dec 3) | 1.5 h | 1.5 h | Lecture, slides, Slack brief |
| Build: tools, agents, verifier, UI, tests (Dec 3) | 2 days | 1 evening | Built with AI coding assistance, then reviewed and run by me |
| Local setup and first runs (Dec 8) | 1 h | 0.5 h | Nested folder and Windows Smart App Control issues |
| Live runs and debugging (Dec 8) | 3 h | 1.5 h | API key (401), rate limit (429), daily limit, json tool error |
| GitHub publishing, secret check, deployment (Dec 8) | 1 h | 1 h | Streamlit Cloud secrets (TOML format) |
| Report, documentation, retake fixes (Dec 8 and 10) | 3 h | 2 h | Instructor review: real outputs, experiments, naming |
| Live runs, human review and code fixes (Dec 10) | 2 h | 1.5 h | Two full runs (about 8–10 min each), experiment, review findings fixed with tests |

## 9. Challenges and solutions

| Challenge | Solution | Evidence of improvement |
|---|---|---|
| An LLM does not visit a URL just because it is in the prompt | Real `fetch_page` / `web_search` / `sec_filings` tools | Evidence tab shows retrieved pages |
| Models can invent sources, links and dates | IDs created by Python; Sources table built from the store; citation check | Test `test_invented_source_rejected`, `[unverified]` replacement |
| Polished but unsupported claims | Deterministic verifier with quote / key-term support check | Claims tab shows rejected claims with reasons |
| Agents sometimes return non-JSON | Pydantic validation + one repair request | Test `test_parse_json_with_fences_and_bad_sections` |
| Server-side fetching risk (SSRF) | `safety.py` checks host, IP and port on every redirect | Test `test_blocks_private_and_local` |
| Prompt injection in web pages | Untrusted-text markers + rules in every prompt; writer has no tools | |
| Nested project folder: "No pyproject.toml found" | Opened the inner folder in VS Code | `uv sync` succeeded |
| Windows Smart App Control blocked `streamlit.exe` | Run `uv run python -m streamlit run app.py` | App opened on localhost:8501 |
| App kept an old API key after `.env` changed (401) | `load_dotenv(override=True)` + restart | Live runs succeeded |
| Groq rate limit 429; 67k tokens in one run | Retry using Groq's wait time; shorter page excerpts | Strategy agent completed in run 2 |
| Daily token limit on gpt-oss-20b | Switched to gpt-oss-120b (separate limit) | Run 3 completed |
| Agents called a non-existent "json" tool (400) | Prompt rule + evidence salvage step | Regression test passes |
| Writer hit the limit on the cloud app, losing all research | Fallback brief built only from verified claims | Regression test passes |
| Target report showed "No sources were cited": the model wrote citations as `【S13】` | Citation formats normalised before checking and building the Sources table | Test `test_fullwidth_citations_are_recognised` |
| A leader from a different company (Target RWE) passed verification because his name was in the cited page | Leaders must be named on the prospect's own website or SEC filings | Test `test_leader_from_third_party_site_is_removed` |
| Teradata source (Dec 2021) had no date and read as current | Publication date read from the URL when the page states none | Test `test_publication_date_from_url` |
| Repairing a saved report without spending tokens | New `evaluate rebuild` command (citations + Sources table from the evidence pack) | Used for the Dec 10 Target report |
| Capital One leadership agent returned no JSON, even after a retry | Salvage step uses Groq JSON mode, then plain text | Test `test_bad_json_is_salvaged_with_json_mode` |
| Strategy claims came from third-party blogs (e.g. a "$500M AI" figure) | Human review labels them as third-party and unverified | `outputs/report_www_capitalone_com_20261210_1411_reviewed.md` |
| Long commands broke when pasted into Git Bash | Saved file names in short variables (`R=...`, `P=...`) | `rebuild` ran successfully |
| Cloud run: leadership agent failed with a new Groq wording, "Parsing failed … failed_generation" | Salvage step now recognises all Groq invalid-tool-output messages | Test `test_groq_parsing_failed_is_recognised` (41 tests) |
| Writer invented product features ("built-in audit trails", "usage-based pricing") in both cloud reports | Writer prompt: describe the product only with the value proposition's words | Prompt rule in `prompts.py`; to re-check on the next run |
| SEC lookup found no filer for "Target Corporation" but 8 filings for "Target" (Agent trace) | Noted as a name-matching limitation; the agent recovered by retrying with the short name | Screenshot `07_target_agent_trace.jpg` |

## 10. Optional enhancements

**Implemented:** product overview upload (PDF/TXT/MD); SEC EDGAR filings integration; Word export
for the template; evidence-pack download and repeatable model/prompt comparison CLI; deterministic
competitor keyword cross-check; per-stage timing and token counts in the UI; four-tab inspection UI
(report, evidence, claims, agent trace).

**Proposed:** account-change alerts (weekly re-run, diff of new sources, sent only after human
approval to a test inbox); CRM export (Salesforce/HubSpot) after approval; caching of retrieved
pages; parallel specialists with rate-limit handling; LLM-as-judge second check on `needs_review`
claims; multilingual sources.

## 11. Production deployment plan

* **Hosting:** Streamlit Community Cloud for a pilot, or a container on AWS (ECS Fargate / App Runner)
  behind an Application Load Balancer for company use.
* **Authentication:** company SSO (OIDC) in front of the app; role-based access.
* **Secrets:** AWS Secrets Manager or Streamlit secrets; key rotation; never in code or logs.
* **Network safety:** keep SSRF checks; egress through a proxy with a domain allow-list; no access
  to internal networks from the fetch container.
* **Privacy & compliance:** public data only; no personal contact details; retention policy for
  reports; respect robots.txt and site terms; SEC fair-access User-Agent.
* **Reliability:** retries with backoff, per-user rate limits, request budgets, page cache
  (e.g. Redis/S3) to reduce cost and repeat fetches.
* **Monitoring:** structured logs of tool calls and verification outcomes (no secrets), token and
  cost dashboards (CloudWatch), alerts on error rates.
* **Cost control:** per-report search/fetch budgets (already implemented), smaller model for
  specialists and larger model only for writing if experiments justify it, monthly spend limits.
* **Maintenance:** pin dependencies with `uv.lock`; scheduled tests; watch Groq model deprecations;
  re-run the evaluation set after any prompt or model change.

## 12. Final output and sources

* **Final one-page brief (Per Scholas template):** `outputs/Khandoker_Nasrin_Ismet_Ara_CAP931_Sales_Report.docx`,
  based on the Dec 10 Target run after human review.
* **Real reports with sources:** Target (`outputs/report_corporate_target_com_20261210_1346_rebuilt.md`,
  raw: `..._1346.md`) and Capital One (`outputs/report_www_capitalone_com_20261210_1411_reviewed.md`,
  raw: `..._1411.md`).
* **Evidence packs:** `outputs/evidence_corporate_target_com_20261210_1346.json`,
  `outputs/evidence_www_capitalone_com_20261210_1411.json`; earlier Dec 8 run: `outputs/target_120b.json`.
* **Experiments:** `outputs/experiments_20261210_1323.md` and `outputs/experiment_20261210_1323_*.md`.
* **Screenshots of the live cloud app (Dec 10):** `docs/screenshots/01_target_form.jpg` … `13_capitalone_claims_tab.jpg`.

---

## Appendix — How to explain the code (presentation notes)

1. **Form → `SalesInputs.from_form`**: validation happens before any API call.
2. **`workflow._live_workflow`**: the controller. Three specialists in order, then verify, write, assemble.
3. **`agents.create_specialist`**: LangChain `create_agent` with a role prompt and tools. The model
   decides *which* tool to call; LangChain executes it and feeds the result back (ReAct loop).
4. **`tools.EvidenceStore`**: every tool result becomes S01, S02… with URL, title and dates.
5. **`verify.verify_claim`**: checks the cited source really supports the claim.
6. **`report.sources_section`**: links come from the store, never from the model.
7. **Tabs in the UI** show the evidence, claim decisions and the tool-call trace.
