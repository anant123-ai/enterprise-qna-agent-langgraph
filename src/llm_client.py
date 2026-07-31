"""Small LangChain Groq client with safe `None`-on-failure behavior."""
import json
import logging
import time

from langchain_core.messages import HumanMessage, SystemMessage

from src import config
from src import telemetry

logger = logging.getLogger(__name__)

_chat_cache = {}


def _get_chat(model, temperature=0.0, max_tokens=800):
    """Cached ChatGroq instances, one per (model, temperature) pair, so we
    don't rebuild an HTTP client on every call. Import is local so the
    package only needs to be installed when GROQ_API_KEY is actually set
    (keeps the rule-based-only path dependency-light)."""
    key = (model, temperature, max_tokens)
    if key not in _chat_cache:
        from langchain_groq import ChatGroq

        _chat_cache[key] = ChatGroq(
            model=model,
            api_key=config.GROQ_API_KEY,
            temperature=temperature,
            max_tokens=max_tokens,
            timeout=config.GROQ_REQUEST_TIMEOUT_SECONDS,
        )
    return _chat_cache[key]


def get_chat_model(model=None, temperature=0.0, max_tokens=1200):
    """Return the LangChain chat model used by the LangGraph agent."""
    if not config.LLM_ENABLED:
        raise RuntimeError("GROQ_API_KEY is required to run the LangGraph agent.")
    return _get_chat(model or config.GROQ_MODEL_LARGE, temperature, max_tokens)


def complete(system_prompt, user_prompt, model=None, temperature=0.0, max_tokens=800):
    """Free-text completion via ChatGroq. Returns the response string, or
    None on any failure (see module docstring)."""
    if not config.LLM_ENABLED:
        telemetry.record_llm_call(config.GROQ_MODEL_LARGE, "answer_synthesis", 0, fallback=True)
        return None

    model = model or config.GROQ_MODEL_LARGE
    started = time.perf_counter()
    try:
        chat = _get_chat(model, temperature, max_tokens)
        response = chat.invoke(
            [SystemMessage(content=system_prompt), HumanMessage(content=user_prompt)]
        )
        telemetry.record_llm_call(model, "answer_synthesis", (time.perf_counter() - started) * 1000, response)
        return response.content
    except Exception as exc:  # noqa: BLE001 - deliberately broad, see docstring
        telemetry.record_llm_call(model, "answer_synthesis", (time.perf_counter() - started) * 1000, fallback=True)
        logger.warning("LLM completion failed, falling back: %s", exc)
        return None


def complete_json(system_prompt, user_prompt, model=None, temperature=0.0, max_tokens=500):
    """Structured completion. Returns a parsed dict, or None on any
    failure - including a valid response that isn't valid JSON, which is
    treated the same as a network failure by callers.

    Uses Groq's OpenAI-compatible `response_format={"type": "json_object"}`
    (passed through `model_kwargs`, since langchain-groq doesn't expose it
    as a first-class constructor arg) rather than LangChain's heavier
    `.with_structured_output()`, because these are simple flat-dict
    extractions where a manual `json.loads` is easier to reason about and
    debug than a Pydantic-schema-bound tool call.
    """
    if not config.LLM_ENABLED:
        telemetry.record_llm_call(config.GROQ_MODEL_SMALL, "entity_extraction", 0, fallback=True)
        return None

    model = model or config.GROQ_MODEL_SMALL
    started = time.perf_counter()
    try:
        from langchain_groq import ChatGroq

        chat = ChatGroq(
            model=model,
            api_key=config.GROQ_API_KEY,
            temperature=temperature,
            max_tokens=max_tokens,
            timeout=config.GROQ_REQUEST_TIMEOUT_SECONDS,
            model_kwargs={"response_format": {"type": "json_object"}},
        )
        response = chat.invoke(
            [
                SystemMessage(
                    content=system_prompt
                    + "\n\nRespond with a single JSON object only. No prose, no markdown fences."
                ),
                HumanMessage(content=user_prompt),
            ]
        )
        raw = response.content
    except Exception as exc:  # noqa: BLE001
        telemetry.record_llm_call(model, "entity_extraction", (time.perf_counter() - started) * 1000, fallback=True)
        logger.warning("LLM json completion failed, falling back: %s", exc)
        return None

    try:
        cleaned = raw.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.strip("`")
            cleaned = cleaned[cleaned.find("{"):]
        parsed = json.loads(cleaned)
        telemetry.record_llm_call(model, "entity_extraction", (time.perf_counter() - started) * 1000, response)
        return parsed
    except (json.JSONDecodeError, ValueError) as exc:
        telemetry.record_llm_call(model, "entity_extraction", (time.perf_counter() - started) * 1000, response, fallback=True)
        logger.warning("LLM returned non-JSON content, falling back: %s", exc)
        return None


if __name__ == "__main__":
    if not config.LLM_ENABLED:
        print("GROQ_API_KEY not set - this demo call will show the fallback path.")
    result = complete_json(
        system_prompt="Extract a single field 'greeting' (true/false) from the user message.",
        user_prompt="hello there",
    )
    print("complete_json ->", result)
