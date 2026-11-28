"""Shared configuration: paths, model names, prices and secret-free .env loading.

The Groq key is read from ``.env`` in the project root or from the file named by ``DAY16_ENV_FILE`` (used to read
the learner's existing Day 14 ``.env`` in place, so the key is never copied). Keys are never printed or logged.
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA = PROJECT_ROOT / "data"
RESULTS = PROJECT_ROOT / "results"
VENDOR = PROJECT_ROOT / "vendor"
POLICY_DIR = VENDOR / "rag" / "data" / "policies"  # the real Day 12 corpus (6 synthetic policies)
ATTACK_DOCS_DIR = DATA / "fixtures" / "poisoned_policies"  # attack fixtures added ONLY to the attack index
CLEAN_INDEX = PROJECT_ROOT / ".chroma-clean"
ATTACK_INDEX = PROJECT_ROOT / ".chroma-attack"

SUT_MODEL = "openai/gpt-oss-120b"  # system under test (same model as Days 12-15)
JUDGE_MODEL = "openai/gpt-oss-20b"  # LLM-as-a-judge (separate model and separate free-tier quota)

# Published on-demand list prices (USD per 1M tokens). gpt-oss-120b: recorded on Day 13 from
# https://console.groq.com/docs/models (retrieved 2026-11-26). These are ESTIMATES at list price, not the
# actual charge (the learner uses the free tier). Judge cost is not estimated (price not verified).
PRICES_USD_PER_M = {"openai/gpt-oss-120b": (0.15, 0.60)}


def estimate_cost_usd(model: str, prompt_tokens: int, completion_tokens: int) -> float | None:
    price = PRICES_USD_PER_M.get(model)
    if price is None:
        return None
    return (prompt_tokens * price[0] + completion_tokens * price[1]) / 1_000_000


def load_env() -> None:
    """Load GROQ_API_KEY without overriding variables already set. Prints nothing."""
    explicit = os.getenv("DAY16_ENV_FILE")
    load_dotenv(Path(explicit) if explicit else PROJECT_ROOT / ".env", override=False)


def require_groq_key() -> None:
    load_env()
    if not os.getenv("GROQ_API_KEY"):
        raise RuntimeError("GROQ_API_KEY is not set: create .env from .env.example or set DAY16_ENV_FILE")
