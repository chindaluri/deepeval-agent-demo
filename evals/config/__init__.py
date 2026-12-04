"""Model and environment settings for the ShopEasy evals."""

import os

from dotenv import load_dotenv

load_dotenv()

os.environ.setdefault("USE_GEMINI_MODEL", "true")
os.environ.setdefault("GEMINI_MODEL_NAME", "gemini-3.1-flash-lite")

from llm import (  # noqa: E402
    GeminiEmbeddingModel,
    PacedGeminiModel,
    chat_model,
    embeddings,
    judge,
)

_EVALS_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_REPO_ROOT = os.path.dirname(_EVALS_DIR)

DATASETS_DIR = os.path.join(_EVALS_DIR, "datasets")
SINGLE_TURN_PATH = os.path.join(DATASETS_DIR, "single_turn.jsonl")
CONVERSATIONS_PATH = os.path.join(DATASETS_DIR, "conversations.jsonl")
POLICIES_PATH = os.path.abspath(os.path.join(_REPO_ROOT, "policies.txt"))

REPORTS_DIR = os.path.join(_EVALS_DIR, "reports")
LATEST_PATH = os.path.join(REPORTS_DIR, "latest.jsonl")
BASELINE_PATH = os.path.join(REPORTS_DIR, "baseline.jsonl")

SCORE_DROP = 0.05

__all__ = [
    "BASELINE_PATH",
    "CONVERSATIONS_PATH",
    "DATASETS_DIR",
    "GeminiEmbeddingModel",
    "LATEST_PATH",
    "PacedGeminiModel",
    "POLICIES_PATH",
    "REPORTS_DIR",
    "SCORE_DROP",
    "SINGLE_TURN_PATH",
    "chat_model",
    "embeddings",
    "judge",
]
