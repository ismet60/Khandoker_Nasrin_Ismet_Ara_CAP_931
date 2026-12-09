"""Validated data shared by the interface, the agents and the workflow.

Two kinds of data live here:
1. SalesInputs  - the six form fields typed by the sales representative.
2. Evidence / Claim / SpecialistOutput - the JSON "contract" passed between
   agents. Pydantic validates every hand-off so a missing key fails loudly
   instead of silently producing a fake report.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, Field, field_validator

MAX_FIELD = 2000
MAX_OVERVIEW = 8000

# Phrases that indicate someone is trying to repurpose the assistant
# (prompt injection or an unrelated task) rather than describe a product.
_INJECTION_PATTERNS = [
    r"ignore (all |any )?(previous|prior|above) (instructions|prompts)",
    r"disregard (the )?(system|previous) (prompt|instructions)",
    r"reveal (your |the )?(system prompt|api key|secret)",
    r"\byou are now (a|an|my)\b",
    r"write (me )?(a |an )?(poem|song|story|essay|joke)",
]


def valid_url(value: str) -> bool:
    """Syntax check only. Network safety (private IPs etc.) is in safety.py."""
    try:
        parsed = urlsplit(value)
        _ = parsed.port  # Raises for malformed port values.
        return (
            parsed.scheme in {"http", "https"}
            and bool(parsed.hostname)
            and "." in (parsed.hostname or "")
            and not parsed.username
            and not parsed.password
            and not any(char.isspace() for char in value)
        )
    except ValueError:
        return False


def looks_off_topic(text: str) -> bool:
    """True when a field contains instructions instead of sales information."""
    lowered = text.lower()
    return any(re.search(pattern, lowered) for pattern in _INJECTION_PATTERNS)


def domain_of(url: str) -> str:
    host = (urlsplit(url).hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


@dataclass(frozen=True)
class SalesInputs:
    product_name: str
    company_url: str
    product_category: str  # category OR a short description; the agents infer the category
    competitors: tuple[str, ...]
    value_proposition: str
    target_customer: str
    product_overview: str = ""  # optional text extracted from an uploaded file

    @classmethod
    def from_form(cls, product_name, company_url, product_category,
                  competitors, value_proposition, target_customer,
                  product_overview: str = ""):
        fields = [product_name, company_url, product_category,
                  value_proposition, target_customer]
        fields = [(field or "").strip() for field in fields]
        labels = ["Product name", "Prospect company URL", "Product category or description",
                  "Value proposition", "Target customer"]
        missing = [label for label, field in zip(labels, fields) if not field]
        if missing or not (competitors or "").strip():
            missing += [] if (competitors or "").strip() else ["Competitor URL(s)"]
            raise ValueError("Complete all required fields: " + ", ".join(missing) + ".")
        if any(len(field) > MAX_FIELD for field in fields):
            raise ValueError("Keep each field under 2,001 characters.")
        if not valid_url(fields[1]):
            raise ValueError("Enter a valid http(s) prospect URL, for example https://www.company.com.")
        urls = tuple(dict.fromkeys(
            line.strip() for line in competitors.splitlines() if line.strip()
        ))
        if len(urls) > 5:
            raise ValueError("Enter at most 5 competitor URLs (one per line).")
        bad = [u for u in urls if not valid_url(u) or len(u) > MAX_FIELD]
        if bad:
            raise ValueError(f"Invalid competitor URL: {bad[0]}")
        if domain_of(fields[1]) in {domain_of(u) for u in urls}:
            raise ValueError("The prospect URL and a competitor URL point to the same website.")
        overview = (product_overview or "").strip()[:MAX_OVERVIEW]
        if any(looks_off_topic(text) for text in [*fields, overview]):
            raise ValueError("This assistant only prepares sales account research. "
                             "Remove instructions or unrelated requests from the form.")
        return cls(fields[0], fields[1], fields[2], urls, fields[3], fields[4], overview)

    def to_dict(self):
        data = asdict(self)
        data["competitors"] = list(self.competitors)
        return data


def example_inputs() -> SalesInputs:
    return SalesInputs.from_form(
        "Intelligent Analytics Platform", "https://example.com",
        "Enterprise Data Analytics", "https://example.org",
        "Automate reporting and improve business intelligence.",
        "Chief Data Officer (example role)",
    )


# ---------------------------------------------------------------------------
# Agent hand-off contract
# ---------------------------------------------------------------------------
ClaimStatus = Literal["confirmed", "inferred", "not_found"]
VerifyStatus = Literal["accepted", "needs_review", "rejected"]
Section = Literal["strategy", "competitors", "leadership", "financials", "signals"]


class Evidence(BaseModel):
    """One retrieved source. Created ONLY by tools, never by the model."""
    source_id: str                 # S01, S02, ...
    url: str
    title: str
    source_type: str               # web_page, search_result, sec_filing, upload
    retrieved_at: str              # ISO date the tool fetched it
    published: str | None = None   # publication date when the page states one
    excerpt: str                   # short passage shown in the report
    text: str = Field(default="", repr=False)  # longer text used for verification


class Claim(BaseModel):
    """One statement an agent wants to make, tied to source IDs."""
    section: Section
    text: str
    source_ids: list[str] = Field(default_factory=list)
    status: ClaimStatus = "inferred"
    quote: str = ""  # short supporting phrase copied from the source
    verification: VerifyStatus | None = None
    verification_reason: str = ""

    @field_validator("source_ids", mode="before")
    @classmethod
    def _normalise_ids(cls, value):
        if isinstance(value, str):
            value = [value]
        return [str(v).strip().upper() for v in (value or []) if str(v).strip()]


class Leader(BaseModel):
    name: str
    role: str
    source_ids: list[str] = Field(default_factory=list)


class SpecialistOutput(BaseModel):
    """What every specialist agent must return as its final JSON message."""
    agent: str
    summary: str = ""
    claims: list[Claim] = Field(default_factory=list)
    leaders: list[Leader] = Field(default_factory=list)
    not_found: list[str] = Field(default_factory=list)
    discovery_questions: list[str] = Field(default_factory=list)
