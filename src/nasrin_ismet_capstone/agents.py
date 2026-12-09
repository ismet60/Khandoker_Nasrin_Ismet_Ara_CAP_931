"""Specialist LangChain agents.

Each specialist is a LangChain `create_agent` graph with its OWN prompt and its
OWN tool instances (so the trace shows which agent called which tool). The
agents decide which searches and pages to use (tool calling), while the
Python controller in workflow.py decides the order of the stages.
"""
from .prompts import COMPETITOR_PROMPT, LEADERSHIP_PROMPT, STRATEGY_PROMPT, WRITER_PROMPT
from .tools import EvidenceStore, build_tools

SPECIALISTS = {
    "strategy_agent": (STRATEGY_PROMPT, True),
    "competitor_agent": (COMPETITOR_PROMPT, False),
    "leadership_agent": (LEADERSHIP_PROMPT, True),
}


def create_specialist(name: str, model, store: EvidenceStore):
    from langchain.agents import create_agent

    prompt, include_sec = SPECIALISTS[name]
    return create_agent(model=model, tools=build_tools(store, name, include_sec=include_sec),
                        system_prompt=prompt, name=name)


def create_writer_agent(model, prompt: str = WRITER_PROMPT):
    from langchain.agents import create_agent

    # No tools on purpose: the writer may only use verified claims.
    return create_agent(model=model, tools=[], system_prompt=prompt, name="writer_agent")
