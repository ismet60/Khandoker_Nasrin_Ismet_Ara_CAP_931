# CAP 931 | Completion checklist (7 rubric categories × 20 points = 140)

| Rubric category | Where it is covered | Status |
|---|---|---|
| 1. Technical setup | uv project, `.env.example`, `test_connection.py`, README §1–2 | Built — confirm on your machine |
| 2. Inputs handling | `models.py` validation, optional upload, category from description | Built |
| 3. LLM selection & use | 3 tool-using specialist agents + writer; `evaluate.py compare` | Built — run experiments, fill doc §6 |
| 4. Data integration & output | Real web/SEC retrieval, evidence store, verifier, one-page brief | Built — run live on 2–3 accounts |
| 5. Optional enhancements | Upload, SEC, .docx export, evidence pack, comparison CLI, trace UI | Built — described in doc §10 |
| 6. Production deployment | Doc §11 deployment plan | Drafted |
| 7. Documentation | `docs/TECHNICAL_DOCUMENTATION.md` → official Per Scholas template | Drafted — fill in measured results |

## Your remaining steps

- [ ] `uv sync`, then run the unit tests (32 should pass).
- [ ] Add `GROQ_API_KEY` and `SEC_USER_AGENT` to `.env`; optional `TAVILY_API_KEY`.
- [ ] `uv run python test_connection.py` — both chat and tool calling OK.
- [ ] Live run: `eval/account_1.json` (Target), `eval/account_2.json` (Capital One), and a missing-data account.
- [ ] Read each report against its Evidence tab. Fix prompts if something is wrong; record the change.
- [ ] Run `evaluate compare` on one evidence pack; fill the experiments table.
- [ ] Test invalid input, an unsafe URL, an unrelated request and a wrong API key; record results.
- [ ] Transfer the best one-page report into the official Per Scholas one-page template.
- [ ] Transfer the documentation into the official Per Scholas documentation template; fill every [FILL IN].
- [ ] Push to GitHub; confirm `.env` is not in the repo; include `uv.lock`.
- [ ] Submit on Canvas by Thursday, December 10, 2026, 4:30 PM ET (submit early for review).
