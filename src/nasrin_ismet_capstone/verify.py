"""Verification stage: deterministic Python checks, no LLM.

A polished answer is not necessarily a correct one, so before the writer
sees anything every claim is checked against the EvidenceStore:

1. Every cited source ID must exist (the model cannot invent sources).
2. The cited source text must actually support the claim: the quote is found
   in the source, or enough of the claim's key words appear in it.
3. Leaders must appear by name in a cited source.
4. Citations in the final report must point to verified sources.
"""
from __future__ import annotations

import json
import re

from pydantic import ValidationError

from .models import Claim, Leader, SpecialistOutput
from .tools import EvidenceStore

_STOP = set("""about above after again against also among and any are because been before being
below between both but can could did does doing down during each few for from further had has have
having here how into its itself just more most must not now off once only other our out over own
same should some such than that the their theirs them then there these they this those through too
under until very was were what when where which while who whom why will with would your company
companies prospect signal hypothesis based""".split())


def _words(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9]+", (text or "").lower()) if len(w) > 3 and w not in _STOP]


def _plain(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", (text or "").lower()))


def parse_specialist_json(text: str, agent: str) -> SpecialistOutput:
    """Extract and validate the final JSON object from an agent message."""
    cleaned = re.sub(r"^```(?:json)?|```$", "", (text or "").strip(), flags=re.MULTILINE).strip()
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start == -1 or end <= start:
        raise ValueError(f"{agent} did not return JSON.")
    try:
        data = json.loads(cleaned[start:end + 1])
    except json.JSONDecodeError as exc:
        raise ValueError(f"{agent} returned invalid JSON: {exc.msg}") from None
    data["agent"] = agent
    # Drop claims with sections the schema does not know instead of failing the whole run.
    valid_sections = {"strategy", "competitors", "leadership", "financials", "signals"}
    data["claims"] = [c for c in data.get("claims", []) if isinstance(c, dict)
                      and c.get("section") in valid_sections and c.get("text")]
    for claim in data["claims"]:
        if claim.get("status") not in {"confirmed", "inferred", "not_found"}:
            claim["status"] = "inferred"
    data["leaders"] = [l for l in data.get("leaders", []) if isinstance(l, dict) and l.get("name")]
    for key in ("not_found", "discovery_questions"):
        data[key] = [str(x) for x in data.get(key, []) if str(x).strip()]
    try:
        return SpecialistOutput.model_validate(data)
    except ValidationError as exc:
        raise ValueError(f"{agent} JSON failed schema validation: {exc.error_count()} error(s).") from None


def support_score(claim: Claim, source_text: str) -> float:
    words = set(_words(claim.text))
    if not words:
        return 0.0
    haystack = set(_words(source_text))
    return len(words & haystack) / len(words)


def verify_claim(claim: Claim, store: EvidenceStore) -> Claim:
    known = [sid for sid in claim.source_ids if store.get(sid)]
    unknown = [sid for sid in claim.source_ids if not store.get(sid)]
    if not claim.source_ids:
        return claim.model_copy(update={"verification": "rejected",
                                        "verification_reason": "No source ID cited."})
    if not known:
        return claim.model_copy(update={"source_ids": [], "verification": "rejected",
                                        "verification_reason": f"Cited unknown source(s): {', '.join(unknown)}."})
    best_score, best_id, quote_found = 0.0, known[0], False
    for sid in known:
        text = store.get(sid).text
        if claim.quote and len(_plain(claim.quote)) >= 12 and _plain(claim.quote) in _plain(text):
            quote_found, best_id = True, sid
            break
        score = support_score(claim, text)
        if score > best_score:
            best_score, best_id = score, sid
    weak = store.get(best_id).source_type == "search_result"
    note = " (search snippet only - weaker evidence)" if weak else ""
    if quote_found:
        status, reason = "accepted", f"Quote found in {best_id}{note}."
    elif best_score >= 0.6:
        status, reason = "accepted", f"{best_score:.0%} of key terms found in {best_id}{note}."
    elif best_score >= 0.35:
        status, reason = "needs_review", f"Only {best_score:.0%} of key terms found in {best_id}."
    else:
        status, reason = "rejected", f"Cited source does not support the claim ({best_score:.0%} term overlap)."
    if unknown:
        reason += f" Removed unknown ID(s): {', '.join(unknown)}."
    return claim.model_copy(update={"source_ids": known, "verification": status, "verification_reason": reason})


def official_domains(prospect_url: str | None) -> set[str]:
    """The prospect's own registrable domain (e.g. target.com) plus SEC EDGAR."""
    from .models import domain_of
    if not prospect_url:
        return set()
    parts = domain_of(prospect_url).split(".")
    return {".".join(parts[-2:]), "sec.gov"}


def _is_official(url: str, domains: set[str]) -> bool:
    from .models import domain_of
    host = domain_of(url)
    return any(host == d or host.endswith("." + d) for d in domains)


def verify_leader(leader: Leader, store: EvidenceStore, domains: set[str] | None = None) -> tuple[bool, str]:
    """A leader must be named in a cited source; when the prospect is known, at least one of
    those sources must be the prospect's own website or SEC (third-party org charts can
    describe a different company with a similar name)."""
    name = _plain(leader.name)
    naming = [s for s in leader.source_ids if store.get(s) and name and name in _plain(store.get(s).text)]
    if not naming:
        return False, "could not be matched to a cited source"
    if domains and not any(_is_official(store.get(s).url, domains) for s in naming):
        return False, "is only named on a third-party site, not the company's own website or SEC filings"
    return True, ""


def verify_outputs(outputs: list[SpecialistOutput], store: EvidenceStore, prospect_url: str | None = None) -> dict:
    domains = official_domains(prospect_url)
    claims, leaders, not_found, questions = [], [], [], []
    for output in outputs:
        for claim in output.claims:
            claims.append(verify_claim(claim, store))
        for leader in output.leaders:
            leader.source_ids = [s.upper() for s in leader.source_ids if store.get(s)]
            ok, reason = verify_leader(leader, store, domains)
            if ok:
                leaders.append(leader)
            else:
                not_found.append(f"Leader '{leader.name}' {reason} and was removed.")
        not_found += output.not_found
        questions += output.discovery_questions
    return {
        "claims": claims,
        "accepted": [c for c in claims if c.verification == "accepted"],
        "needs_review": [c for c in claims if c.verification == "needs_review"],
        "rejected": [c for c in claims if c.verification == "rejected"],
        "leaders": leaders,
        "not_found": list(dict.fromkeys(not_found)),
        "discovery_questions": list(dict.fromkeys(questions))[:6],
    }


def check_report_citations(report: str, allowed_ids: set[str]) -> tuple[str, list[str]]:
    """Remove citations to sources that were not verified. Returns (report, removed IDs)."""
    from .report import normalize_citations
    report = normalize_citations(report)
    removed: list[str] = []

    def _fix(match):
        ids = [i.strip().upper() for i in match.group(1).split(",")]
        keep = [i for i in ids if i in allowed_ids]
        removed.extend(i for i in ids if i not in allowed_ids)
        return f"[{', '.join(keep)}]" if keep else "[unverified]"

    fixed = re.sub(r"\[(S\d{2,3}(?:\s*,\s*S\d{2,3})*)\]", _fix, report)
    return fixed, sorted(set(removed))


def find_competitor_mentions(prospect_url: str, competitor_urls, store: EvidenceStore) -> list[str]:
    """Deterministic double-check: does any prospect-domain page mention a competitor brand?"""
    from .models import domain_of

    prospect = domain_of(prospect_url)
    prospect_texts = [e for e in store.all() if domain_of(e.url).endswith(prospect)]
    lines = []
    for url in competitor_urls:
        brand = domain_of(url).split(".")[0]
        hits = [e.source_id for e in prospect_texts if len(brand) > 2 and brand in e.text.lower()]
        lines.append(f"{brand}: mentioned on prospect's own pages {', '.join(hits)}" if hits
                     else f"{brand}: not mentioned on the prospect pages that were retrieved")
    return lines
