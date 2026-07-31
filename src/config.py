"""Environment-backed configuration for optional external services."""
import os
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv()  # loads .env into os.environ if present; no-op otherwise
except ImportError:
    pass  # python-dotenv is optional - env vars set another way still work

GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "").strip()
TAVILY_API_KEY = os.environ.get("TAVILY_API_KEY", "").strip()

# Groq-hosted models. A small/cheap model for narrow, structured tasks
# (extraction, classification, validation) and a larger one for the one
# step where quality is user-visible and costly to get wrong (synthesis).
# See docs/cost_latency_analysis.md for the reasoning behind this split.
GROQ_MODEL_SMALL = os.environ.get("GROQ_MODEL_SMALL", "llama-3.1-8b-instant")
GROQ_MODEL_LARGE = os.environ.get("GROQ_MODEL_LARGE", "llama-3.3-70b-versatile")

GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"
GROQ_REQUEST_TIMEOUT_SECONDS = float(os.environ.get("GROQ_TIMEOUT_SECONDS", "15"))

# Durable local conversation memory for the prototype. A production service
# would replace this SQLite file with a managed Postgres checkpointer.
MEMORY_DB_PATH = Path(os.environ.get(
    "MEMORY_DB_PATH",
    Path(__file__).resolve().parents[1] / "data" / "conversation_memory.sqlite",
))

# Local request-performance audit data. This contains aggregate timing and
# token counts only; prompts, answers and credentials are never written.
OBSERVABILITY_DB_PATH = Path(os.environ.get(
    "OBSERVABILITY_DB_PATH",
    Path(__file__).resolve().parents[1] / "data" / "request_metrics.sqlite",
))

# The single source of truth for "should we attempt real LLM calls at all".
# False whenever there's no key - the graph nodes never need to know why.
LLM_ENABLED = bool(GROQ_API_KEY) and os.environ.get("DISABLE_LLM", "").lower() != "true"

# Optional: set LANGCHAIN_TRACING_V2=true (+ LANGCHAIN_API_KEY) in the
# environment to get full LangSmith traces of every graph run - node by
# node, with the exact prompts/tool calls/tokens for each. Not required to
# run the project; called out here because it's the recommended way to
# observe a LangGraph app in production (see docs/cost_latency_analysis.md).
LANGCHAIN_TRACING_V2 = os.environ.get("LANGCHAIN_TRACING_V2", "").lower() == "true"
