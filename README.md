# CAP 931 | AI Sales Research Assistant (Multi-Agent)

**Live demo:** https://nasrin-sales-research.streamlit.app

**Real outputs (Target Corporation, live run Dec 8, 2026):** [report](outputs/target_120b.docx) · [evidence pack, 64 sources](outputs/target_120b.json) · [one-page brief](outputs/Khandoker_Nasrin_Ismet_Ara_CAP931_Sales_Report.docx) · [technical documentation](outputs/Khandoker_Nasrin_Ismet_Ara_CAP931_Technical_Documentation.docx)


A Streamlit prototype that helps a new sales representative prepare for a meeting. It takes six
inputs about the product being sold and the prospect, researches **real public sources** (company
website, newsroom, careers pages, SEC EDGAR filings, competitor pages), verifies every claim against
the retrieved text, and produces a **one-page account brief** with traceable source IDs (S01, S02 …).
It separates **confirmed facts** from **signals and hypotheses**, and reports missing information as
"Not found in reviewed sources".

## 1. Quick start (Windows / Git Bash, VS Code)

```shell
cd nasrin_ismet_capstone
code .
uv sync
uv run python -m streamlit run app.py
```

Open <http://localhost:8501>. (`python -m streamlit` also works when Windows Smart App
Control blocks the `streamlit.exe` launcher.) Choose **Offline demo** and click **Generate sales report** to see the
full pipeline with fictional data (no API key, no network).

## 2. Live mode setup

```shell
cp .env.example .env
```

Edit `.env`:

```dotenv
GROQ_API_KEY=your_key_from_console.groq.com/keys
GROQ_MODEL=openai/gpt-oss-20b
TAVILY_API_KEY=            # optional; empty = DuckDuckGo search
SEC_USER_AGENT=Your Name your.email@example.com
```

```shell
uv run python test_connection.py      # checks chat + tool calling
uv run python -m streamlit run app.py  # choose "Live research"
```

Command-line run without the UI (saves the report and an evidence pack in `outputs/`):

```shell
uv run python -m nasrin_ismet_capstone.evaluate run eval/account_1.json
```

## 3. Architecture

```mermaid
flowchart TD
    A[Streamlit form: 6 inputs + optional overview upload] --> B[Validate inputs<br/>URL format, empty fields, off-topic / injection text]
    B --> C1[Strategy agent<br/>web_search · fetch_page · sec_filings]
    C1 --> C2[Competitor agent<br/>web_search · fetch_page]
    C2 --> C3[Leadership agent<br/>web_search · fetch_page · sec_filings]
    C1 & C2 & C3 --> S[(Evidence store<br/>S01..Sn: URL, title, dates, excerpt, text)]
    C3 --> V[Verifier - Python<br/>source IDs exist · source text supports claim · leaders named in source]
    S --> V
    V --> W[Writer agent - no tools<br/>verified claims only]
    W --> R[Assembler - Python<br/>remove unverified citations · fill missing sections · real Sources table]
    R --> U[Report, Evidence, Claims, Agent trace tabs<br/>Download .md / .docx / evidence .json]
```

| Stage | Type | What it does |
|---|---|---|
| Strategy agent | LangChain `create_agent` + tools | Prospect site, press releases, executive statements, 10-K, hiring signals |
| Competitor agent | LangChain `create_agent` + tools | Learns competitor product names, searches for mentions with the prospect |
| Leadership agent | LangChain `create_agent` + tools | Leaders relevant to the target role, with titles as written in the source |
| Verifier | Deterministic Python | Rejects invented IDs, checks claim-to-source support, removes unmatched leaders |
| Writer agent | LangChain `create_agent`, no tools | One-page brief from verified claims only |
| Assembler | Deterministic Python | Citation check, required sections, Sources table built from the evidence store |

**Orchestration choice.** The order of stages is a fixed Python controller (`workflow.py`), so the
system is **not** an autonomous planner. Inside each research stage the agent decides which
searches and pages to use (tool calling). Hand-offs are JSON validated by Pydantic (`models.py`).
Specialists run sequentially to stay within Groq rate limits; one failed specialist produces a
warning, but if all fail, or no source can be retrieved, the app shows an error instead of a report.

## 4. Data sources and evidence rules

| Source | Tool | Notes |
|---|---|---|
| Prospect website, newsroom, careers, leadership pages | `fetch_page` | HTML and PDF text extraction |
| Web search | `web_search` | Tavily if `TAVILY_API_KEY` is set, otherwise DuckDuckGo |
| SEC EDGAR (10-K, 10-Q, 8-K, proxy) | `sec_filings` | Free official API; US public companies only |
| Competitor pages | `fetch_page` | Context about the competitor, not proof of a relationship |

* Every retrieved item gets a stable ID with URL, title, publication date (if the page states one),
  retrieval date, excerpt and stored text. IDs are created by Python, never by the model.
* A job posting mentioning a tool is a **signal** of requested skills, not proof of a purchase.
* Missing competitors are reported as "not found in reviewed sources", never "does not use".

## 5. Security and boundaries

* **Read-only:** no emails, posts or external actions.
* **SSRF protection** (`safety.py`): only public http(s) hosts on ports 80/443; private, loopback,
  link-local and cloud-metadata addresses are blocked, checked again on every redirect.
* **Limits:** 15 s timeout, 5 MB download cap, 3 redirects, per-report search/fetch budgets.
* **Untrusted content:** page text is wrapped in `BEGIN/END UNTRUSTED PAGE TEXT` markers and every
  prompt says to treat it as data. Form fields with injection or unrelated requests are rejected.
* **Secrets:** only in `.env` (git-ignored). Raw provider errors are not shown in the UI.
* **Privacy:** no confidential customer data; the leadership agent excludes personal contact details.

## 6. Tests and evaluation

```shell
uv run python -m unittest discover -s tests -v
```

35 tests, no paid calls and no network: input validation, SSRF blocking, HTML extraction, stable
source IDs, tool failures, budgets, verifier accept/review/reject, invented sources and leaders,
citation clean-up, report sections, .docx export, and a **full live-pipeline integration test** that
runs the real LangChain agent graphs with a scripted model and mocked web pages.

Model and prompt comparison on the **same evidence**:

```shell
uv run python -m nasrin_ismet_capstone.evaluate run eval/account_1.json
uv run python -m nasrin_ismet_capstone.evaluate compare outputs/evidence_<name>.json \
    --models openai/gpt-oss-20b openai/gpt-oss-120b
```

`compare` runs the constrained writer prompt on each model plus the baseline prompt
("Tell me about this company") and saves a scored table in `outputs/experiments_<time>.md`.
Test accounts are in `eval/`: a normal account, a second industry, and a missing-data case.

## 7. Project layout

```text
nasrin_ismet_capstone/
├── app.py                         Streamlit UI
├── test_connection.py             Groq chat + tool-calling check
├── eval/                          Test-account inputs
├── outputs/                       Generated reports, evidence packs, experiments (git-ignored except demo)
├── docs/
│   ├── TECHNICAL_DOCUMENTATION.md Draft for the Per Scholas template
│   └── LEARNER_CHECKLIST.md
├── src/nasrin_ismet_capstone/
│   ├── models.py                  Inputs + JSON hand-off contract (Pydantic)
│   ├── safety.py                  URL / SSRF checks
│   ├── tools.py                   Evidence store, web_search, fetch_page, sec_filings
│   ├── prompts.py                 Specialist, writer and baseline prompts
│   ├── agents.py                  LangChain agent definitions
│   ├── verify.py                  Deterministic verification
│   ├── report.py                  Sections, Sources table, .docx export
│   ├── workflow.py                Controller + offline demo
│   ├── evaluate.py                CLI runs and experiments
│   └── config.py                  Groq configuration
└── tests/test_mvp.py
```

## 8. Version control

```shell
git init -b main
git check-ignore .env          # must print .env
git add .
git diff --cached --name-only  # confirm .env is NOT listed
git commit -m "CAP 931 capstone: multi-agent sales research assistant"
git remote add origin https://github.com/ismet60/Khandoker_Nasrin_Ismet_Ara_CAP_931.git
git push -u origin main
```

## 9. Known limitations

* Sites that need JavaScript or block bots return little text; the agent is told to try other sources.
* The verifier checks that sources **support** claims by key-term overlap and quotes; it cannot
  prove a claim is true. A human must review the brief before a meeting.
* DuckDuckGo search can be rate-limited; a Tavily key gives more reliable results.
* SEC filings cover US public companies only; private companies show "not a SEC filer".

## 10. References

[GroqCloud docs](https://console.groq.com/docs/overview) ·
[Groq models](https://console.groq.com/docs/models) ·
[LangChain agents](https://docs.langchain.com/oss/python/langchain/agents) ·
[LangChain Groq](https://docs.langchain.com/oss/python/integrations/chat/groq) ·
[SEC EDGAR APIs](https://www.sec.gov/search-filings/edgar-application-programming-interfaces) ·
[Streamlit docs](https://docs.streamlit.io/) · [uv](https://docs.astral.sh/uv/)
