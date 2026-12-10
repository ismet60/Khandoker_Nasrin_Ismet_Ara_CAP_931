"""Command-line runs and repeatable experiments (may incur Groq API charges).

1) Generate a full report without the UI and save an evidence pack:
     uv run python -m nasrin_ismet_capstone.evaluate run eval/account_1.json

3) Repair a saved report's citations and Sources table (no API call):
     uv run python -m nasrin_ismet_capstone.evaluate rebuild outputs/<report>.md outputs/<pack>.json

2) Compare models and prompts on the SAME saved evidence (fair comparison):
     uv run python -m nasrin_ismet_capstone.evaluate compare outputs/<pack>.json \
         --models openai/gpt-oss-20b openai/gpt-oss-120b

The comparison changes ONE thing at a time (model or writer prompt) while the
input and evidence stay fixed, then scores each output automatically.
"""
from __future__ import annotations

import argparse
import json
import re
import time
from datetime import datetime
from pathlib import Path

OUTPUTS = Path(__file__).resolve().parents[2] / "outputs"


def score_report(report: str, allowed_ids: set[str]) -> dict:
    """Automatic quality checks. Human review of accuracy is still required."""
    from .report import REQUIRED_HEADINGS

    cited = re.findall(r"S\d{2,3}", " ".join(re.findall(r"\[(S\d{2,3}(?:\s*,\s*S\d{2,3})*)\]", report)))
    valid = [c for c in cited if c in allowed_ids]
    bullets = [line for line in report.splitlines() if line.strip().startswith(("-", "*"))]
    uncited = [b for b in bullets if "[S" not in b and "not found" not in b.lower()
               and "hypothesis" not in b.lower() and "?" not in b]
    return {
        "sections_present": f"{sum(h.lower() in report.lower() for h in REQUIRED_HEADINGS)}/{len(REQUIRED_HEADINGS)}",
        "citations": len(cited),
        "citation_validity": f"{(len(valid) / len(cited)):.0%}" if cited else "n/a (none)",
        "uncited_bullets": len(uncited),
        "words": len(report.split()),
    }


def _run_writer(payload: dict, model_name: str, prompt: str) -> tuple[str, float, int]:
    from .agents import create_writer_agent
    from .config import get_model
    from .workflow import message_text

    model = get_model(model_name)
    started = time.perf_counter()
    result = create_writer_agent(model, prompt).invoke(
        {"messages": [{"role": "user", "content": json.dumps(payload, indent=1)}]},
        config={"recursion_limit": 6})
    elapsed = time.perf_counter() - started
    tokens = sum(int((getattr(m, "usage_metadata", None) or {}).get("total_tokens", 0)) for m in result["messages"])
    return message_text(result["messages"][-1]).strip(), elapsed, tokens


def compare(pack_path: str, models: list[str]) -> Path:
    from .prompts import BASELINE_WRITER_PROMPT, WRITER_PROMPT

    pack = json.loads(Path(pack_path).read_text(encoding="utf-8"))
    payload = pack["writer_payload"]
    allowed = {sid for key in ("verified_claims", "claims_needing_review")
               for c in payload.get(key, []) for sid in c["source_ids"]}
    allowed |= {sid for l in payload.get("leaders", []) for sid in l["source_ids"]}
    experiments = [(m, "constrained", WRITER_PROMPT) for m in models]
    experiments.append((models[0], "baseline", BASELINE_WRITER_PROMPT))
    rows, stamp = [], datetime.now().strftime("%Y%m%d_%H%M")
    OUTPUTS.mkdir(exist_ok=True)
    for i, (model_name, prompt_name, prompt) in enumerate(experiments, 1):
        print(f"[{i}/{len(experiments)}] {model_name} · {prompt_name} prompt …")
        try:
            report, seconds, tokens = _run_writer(payload, model_name, prompt)
            row = {"experiment": i, "model": model_name, "prompt": prompt_name,
                   "latency_s": round(seconds, 1), "tokens": tokens, **score_report(report, allowed)}
            (OUTPUTS / f"experiment_{stamp}_{i}_{prompt_name}_{model_name.replace('/', '_')}.md").write_text(
                report, encoding="utf-8")
        except Exception as exc:
            row = {"experiment": i, "model": model_name, "prompt": prompt_name, "error": type(exc).__name__}
        rows.append(row)
        print("   ", row)
    keys = list(dict.fromkeys(k for r in rows for k in r))
    table = ["| " + " | ".join(keys) + " |", "|" + "---|" * len(keys)]
    table += ["| " + " | ".join(str(r.get(k, "")) for k in keys) + " |" for r in rows]
    out = OUTPUTS / f"experiments_{stamp}.md"
    out.write_text("# Writer experiments (same inputs, same evidence)\n\n"
                   f"Evidence pack: `{Path(pack_path).name}`\n\n" + "\n".join(table) +
                   "\n\nAutomatic scores only. Read each saved report and judge accuracy, relevance "
                   "and completeness yourself before drawing conclusions.\n", encoding="utf-8")
    print(f"\nSaved {out}")
    return out


def run(inputs_path: str, model_name: str | None = None) -> Path:
    from .config import get_model
    from .models import SalesInputs
    from .workflow import run_sales_workflow

    data = json.loads(Path(inputs_path).read_text(encoding="utf-8"))
    inputs = SalesInputs.from_form(data["product_name"], data["company_url"], data["product_category"],
                                   "\n".join(data["competitors"]), data["value_proposition"],
                                   data["target_customer"])
    result = run_sales_workflow(inputs, mode="live", model=get_model(model_name), progress=print)
    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    slug = re.sub(r"[^a-z0-9]+", "_", inputs.company_url.lower().split("//")[-1]).strip("_")[:40]
    OUTPUTS.mkdir(exist_ok=True)
    (OUTPUTS / f"report_{slug}_{stamp}.md").write_text(result.report, encoding="utf-8")
    pack = OUTPUTS / f"evidence_{slug}_{stamp}.json"
    pack.write_text(json.dumps(result.evidence_pack(), indent=2), encoding="utf-8")
    print(f"\nWarnings: {result.warnings}\nTimings: {result.timings}\nTokens: {result.tokens}")
    print(f"Saved report and evidence pack: {pack}")
    return pack


def rebuild(report_path: str, pack_path: str) -> Path:
    """Repair an existing report WITHOUT calling the model: normalise citations, add
    publication dates found in URLs, and regenerate the Sources table from the evidence pack."""
    from .models import Evidence
    from .report import cited_ids, normalize_citations, sources_section
    from .tools import date_from_url

    report = Path(report_path).read_text(encoding="utf-8")
    pack = json.loads(Path(pack_path).read_text(encoding="utf-8"))
    evidence = []
    for item in pack["evidence"]:
        item = dict(item)
        item["published"] = item.get("published") or date_from_url(item["url"])
        evidence.append(Evidence.model_validate(item))
    body = normalize_citations(re.split(r"\n## 7\. Sources", report)[0]).rstrip()
    known = {e.source_id for e in evidence}
    unknown = [i for i in cited_ids(body) if i not in known]
    fixed = body + "\n\n" + sources_section(evidence, cited_ids(body)) + "\n"
    out = Path(report_path).with_name(Path(report_path).stem + "_rebuilt.md")
    out.write_text(fixed, encoding="utf-8")
    print(f"Cited sources: {', '.join(cited_ids(body)) or 'none'}")
    if unknown:
        print(f"WARNING: cited IDs not in the evidence pack: {', '.join(unknown)}")
    print(f"Saved {out}")
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    p_run = sub.add_parser("run", help="Generate a live report from an inputs JSON file")
    p_run.add_argument("inputs")
    p_run.add_argument("--model")
    p_cmp = sub.add_parser("compare", help="Compare writer models/prompts on a saved evidence pack")
    p_cmp.add_argument("pack")
    p_cmp.add_argument("--models", nargs="+", default=["openai/gpt-oss-20b", "openai/gpt-oss-120b"])
    p_fix = sub.add_parser("rebuild", help="Repair citations and the Sources table of a saved report (no API call)")
    p_fix.add_argument("report")
    p_fix.add_argument("pack")
    args = parser.parse_args()
    if args.command == "run":
        run(args.inputs, args.model)
    elif args.command == "rebuild":
        rebuild(args.report, args.pack)
    else:
        compare(args.pack, args.models)


if __name__ == "__main__":
    main()
