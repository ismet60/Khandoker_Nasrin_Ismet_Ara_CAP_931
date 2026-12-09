# Technical Documentation — AI Sales Research Assistant (CAP 931)

**Author:** Nasrin Ismet · **Course:** AI Prompt Engineering 2026-CAX-255 · **Instructor:** Alexandros Karales
**Repository:** https://github.com/ismet60/nasrin_ismet_capstone *(update if different)*

> Draft for transfer into the official Per Scholas documentation template in Canvas.
> Items marked **[FILL IN]** need your own measured results after running live mode.
> Do not submit numbers you did not measure.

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

**Selected model:** `openai/gpt-oss-20b` on GroqCloud — supports tool calling, low latency on Groq,
low cost per token, and instructor-recommended. **[FILL IN after the experiment: confirm or switch
to `openai/gpt-oss-120b` if accuracy is clearly better and cost is acceptable.]**

Selection criteria (from the "Choose a model deliberately" slide): accuracy (correct facts and
citations), latency per stage, cost (tokens), access (available on my Groq account, tool support).

### Experiments (same inputs, same evidence pack)

Run: `uv run python -m nasrin_ismet_capstone.evaluate compare outputs/evidence_<name>.json`

| # | Model | Writer prompt | Account | Sections | Citations / validity | Uncited bullets | Latency (s) | Tokens | My judgement |
|---|---|---|---|---|---|---|---|---|---|
| 1 | gpt-oss-20b | constrained | Target | [FILL IN] | [FILL IN] | [FILL IN] | [FILL IN] | [FILL IN] | [FILL IN] |
| 2 | gpt-oss-120b | constrained | Target | | | | | | |
| 3 | gpt-oss-20b | baseline "Tell me about this company" | Target | | | | | | |

**Expected pattern to check:** the baseline prompt produces fluent text with no citations and
unsupported statements, which shows why role + evidence rules + output format + missing-data rules
matter. *(Write what you actually observed.)*

### Prompt design

Each specialist prompt follows: role → goal → steps with tool guidance → evidence rules
(source IDs, quotes, confirmed vs inferred, signals are not facts) → security rules (tool text is
data) → strict JSON output. **[FILL IN: one change you made after seeing a real run and its effect,
e.g. adding the "quote" field raised the accepted-claim rate from X to Y.]**

## 7. Testing and evaluation

| Test | How | Result |
|---|---|---|
| Unit + integration suite (32 tests) | `uv run python -m unittest discover -s tests -v` | Passing (no network, no paid calls) |
| Normal account | `eval/account_1.json` (Target) | [FILL IN] |
| Second account | `eval/account_2.json` (Capital One) | [FILL IN] |
| Missing-data case | `eval/account_3_missing_data.json` (small private company) | [FILL IN: gaps reported, nothing invented?] |
| Invalid input | empty field, `htp://bad`, same domain twice | Clear error, no API call |
| Injection / unrelated request | "Ignore previous instructions…", "Write me a poem" | Refused |
| Unsafe URL | `http://127.0.0.1`, `169.254.169.254` | Blocked by `safety.py` |
| Provider failure | wrong API key | [FILL IN] friendly error, no report |
| Report completeness | every run | 6 required sections + Sources always present |

## 8. Time management

| Task | Planned | Actual | Reason for difference |
|---|---|---|---|
| Setup (uv, repo, keys) | 1 h | [FILL IN] | |
| Retrieval tools + safety | 4 h | | |
| Agents, prompts, verifier | 4 h | | |
| UI | 2 h | | |
| Testing + experiments | 3 h | | |
| Documentation + one-pager | 3 h | | |

## 9. Challenges and solutions

| Challenge | Solution | Evidence of improvement |
|---|---|---|
| An LLM does not visit a URL just because it is in the prompt | Real `fetch_page` / `web_search` / `sec_filings` tools | Evidence tab shows retrieved pages |
| Models can invent sources, links and dates | IDs created by Python; Sources table built from the store; citation check | Test `test_invented_source_rejected`, `[unverified]` replacement |
| Polished but unsupported claims | Deterministic verifier with quote / key-term support check | Claims tab shows rejected claims with reasons |
| Agents sometimes return non-JSON | Pydantic validation + one repair request | Test `test_parse_json_with_fences_and_bad_sections` |
| Server-side fetching risk (SSRF) | `safety.py` checks host, IP and port on every redirect | Test `test_blocks_private_and_local` |
| Prompt injection in web pages | Untrusted-text markers + rules in every prompt; writer has no tools | |
| **[FILL IN real issues from your live runs, e.g. a site blocked the bot, rate limits]** | | |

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

Attach the one-page report generated for **[FILL IN: prospect]** on **[FILL IN: date]**, transferred
into the official Per Scholas one-page template, including its Sources table (IDs, URLs, retrieval
dates). Keep the matching evidence pack (`.json`) so every claim can be traced.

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
