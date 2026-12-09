"""Centralized provider configuration. No API calls at import time."""
import os
from pathlib import Path

DEFAULT_MODEL = "openai/gpt-oss-20b"


def load_env():
    from dotenv import load_dotenv

    # Load from the project root when running the src layout.
    load_dotenv(Path(__file__).resolve().parents[2] / ".env", override=True)


def get_model(model_name: str | None = None, temperature: float = 0.1):
    from langchain_groq import ChatGroq

    load_env()
    if not os.getenv("GROQ_API_KEY", "").strip():
        raise ValueError("GROQ_API_KEY is missing. Copy .env.example to .env.")
    model = (model_name or os.getenv("GROQ_MODEL", DEFAULT_MODEL)).strip() or DEFAULT_MODEL
    return ChatGroq(model=model, temperature=temperature, timeout=90, max_retries=2)


def model_label(model) -> str:
    return str(getattr(model, "model_name", None) or getattr(model, "model", None) or "Groq model")
