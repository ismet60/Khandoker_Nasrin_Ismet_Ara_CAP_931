"""Streamlit entry point. Run with: uv run streamlit run app.py"""
from datetime import date
from io import BytesIO

import streamlit as st

from nasrin_ismet_capstone.models import SalesInputs, example_inputs
from nasrin_ismet_capstone.report import to_docx
from nasrin_ismet_capstone.workflow import run_sales_workflow

st.set_page_config(page_title="AI Sales Research Assistant", page_icon="📊", layout="wide")
st.title("AI Sales Research Assistant")
st.caption("CAP 931 capstone · Nasrin Ismet · Groq + LangChain multi-agent research + Streamlit")

with st.sidebar:
    st.header("Execution mode")
    mode = st.radio("Choose a mode", ["live", "demo"], format_func=lambda m: {
        "demo": "Offline demo (fictional data, no API key)",
        "live": "Live research (Groq + public web; API charges may apply)"}[m])
    st.info("Live mode: three specialist agents search the public web, read pages and SEC filings, "
            "a Python verifier checks every claim against its source, and a writer agent drafts the brief.")
    st.markdown("**Scope:** sales account research only. Read-only. Do not enter confidential "
                "customer or personal data.")


def _read_upload(upload) -> str:
    if upload is None:
        return ""
    data = upload.getvalue()
    if len(data) > 5_000_000:
        raise ValueError("Product overview file must be under 5 MB.")
    if upload.name.lower().endswith(".pdf"):
        from pypdf import PdfReader
        return "\n".join((p.extract_text() or "") for p in PdfReader(BytesIO(data)).pages[:15])
    return data.decode("utf-8", errors="replace")


sample = example_inputs()
with st.form("sales_form"):
    st.subheader("Account information")
    left, right = st.columns(2)
    with left:
        product_name = st.text_input("1. Product name *", placeholder=sample.product_name)
        company_url = st.text_input("2. Prospect company URL *", placeholder="https://www.company.com")
        product_category = st.text_input("3. Product category or short description *",
                                         placeholder=sample.product_category,
                                         help="If you type a description, the agents infer the category.")
    with right:
        competitors = st.text_area("4. Competitor URL(s) * (one per line, max 5)",
                                   placeholder="https://www.competitor.com", height=90)
        value_proposition = st.text_area("5. Value proposition *", placeholder=sample.value_proposition, height=90)
        target_customer = st.text_input("6. Target customer (role) *", placeholder="Chief Data Officer")
    upload = st.file_uploader("Optional: product overview sheet (PDF, TXT or MD)", type=["pdf", "txt", "md"])
    submitted = st.form_submit_button("Generate sales report", type="primary")

if submitted:
    st.session_state.pop("result", None)
    try:
        if mode == "demo" and not company_url.strip():
            inputs = sample  # allow a one-click demo
        else:
            inputs = SalesInputs.from_form(product_name, company_url, product_category, competitors,
                                           value_proposition, target_customer, _read_upload(upload))
    except ValueError as exc:  # our own validation messages are safe to show
        st.error(str(exc))
        st.stop()
    try:
        with st.status("Running the sales research workflow…", expanded=True) as status:
            result = run_sales_workflow(inputs, mode=mode, progress=lambda msg: status.write(f"⏳ {msg}…"))
            status.update(label="Report ready", state="complete", expanded=False)
        st.session_state["result"] = result
        st.session_state["inputs"] = inputs
    except ValueError as exc:
        msg = str(exc)
        st.error("Configuration problem: " + (msg if "GROQ_API_KEY" in msg else "check the API key and model ID in .env."))
    except Exception as exc:  # do not print raw provider errors (they can contain request details)
        st.error(f"The workflow failed ({type(exc).__name__}) and no report was produced. "
                 "Check the API key, model access, rate limits and network, then try again. "
                 "Run `uv run python test_connection.py` to test the Groq connection.")
        if isinstance(exc, RuntimeError):
            st.caption(str(exc)[:300])

# Results live in session_state so they survive Streamlit reruns (e.g. clicking download).
result = st.session_state.get("result")
if result is not None:
    st.divider()
    accepted = sum(c.verification == "accepted" for c in result.claims)
    a, b, c, d = st.columns(4)
    a.metric("Run mode", result.mode)
    b.metric("Sources retrieved", len(result.evidence))
    c.metric("Claims verified", f"{accepted}/{len(result.claims)}")
    d.metric("Tokens used", f"{result.tokens.get('total_tokens', 0):,}")
    st.caption(f"Model: `{result.model}` · Stage times (s): {result.timings or 'n/a'}")
    for warning in result.warnings:
        st.warning(warning)

    report_tab, evidence_tab, claims_tab, trace_tab = st.tabs(
        ["📄 Sales report", "🔗 Evidence (sources)", "✅ Claims & verification", "🧭 Agent trace"])
    with report_tab:
        st.markdown(result.report)
    with evidence_tab:
        st.dataframe([{"ID": e.source_id, "Title": e.title, "URL": e.url, "Type": e.source_type,
                       "Published": e.published or "not stated", "Retrieved": e.retrieved_at,
                       "Excerpt": e.excerpt} for e in result.evidence],
                     width="stretch", hide_index=True,
                     column_config={"URL": st.column_config.LinkColumn("URL")})
    with claims_tab:
        st.dataframe([{"Section": cl.section, "Claim": cl.text, "Sources": ", ".join(cl.source_ids),
                       "Agent status": cl.status, "Verifier": cl.verification,
                       "Reason": cl.verification_reason} for cl in result.claims],
                     width="stretch", hide_index=True)
    with trace_tab:
        st.markdown("**Tool calls (in order)**")
        st.dataframe(result.tool_log or [{"info": "No tools are called in demo mode."}],
                     width="stretch", hide_index=True)
        st.markdown("**Specialist summaries**")
        st.text(result.research)
        with st.expander("Raw specialist JSON hand-offs"):
            st.json(result.specialist_outputs)

    # Download buttons stay OUTSIDE the form.
    name = f"sales_brief_{date.today().isoformat()}"
    col1, col2, col3 = st.columns(3)
    col1.download_button("Download report (.md)", data=result.report, file_name=f"{name}.md",
                         mime="text/markdown")
    col2.download_button("Download report (.docx)", data=to_docx(result.report), file_name=f"{name}.docx",
                         mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    if result.mode == "live":
        import json
        col3.download_button("Download evidence pack (.json)", file_name=f"evidence_{name}.json",
                             data=json.dumps(result.evidence_pack(), indent=2), mime="application/json",
                             help="Use with evaluate.py to compare models/prompts on the same evidence.")
