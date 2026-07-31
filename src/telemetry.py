"""Per-request performance telemetry for the local prototype.

Metrics deliberately exclude prompts, answers, API keys, and user identifiers.
They are useful for demo analysis locally and can be replaced with an OpenTelemetry
exporter in a deployed service.
"""
import contextvars
import json
import logging
import sqlite3
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone

from src import config

logger = logging.getLogger("zenova.request_metrics")
_current_metrics = contextvars.ContextVar("current_request_metrics", default=None)


@dataclass
class RequestMetrics:
    request_id: str
    started_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    started_perf: float = field(default_factory=time.perf_counter, repr=False)
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    llm_latency_ms: float = 0.0
    llm_calls: list[dict] = field(default_factory=list)
    fallback_used: bool = False

    def public(self, intent=None, sources=None):
        return {
            "request_id": self.request_id,
            "latency_ms": round((time.perf_counter() - self.started_perf) * 1000, 2),
            "llm_latency_ms": round(self.llm_latency_ms, 2),
            "llm_calls": self.llm_calls,
            "token_usage": {
                "prompt_tokens": self.prompt_tokens,
                "completion_tokens": self.completion_tokens,
                "total_tokens": self.total_tokens,
            },
            "fallback_used": self.fallback_used,
            "intent": intent,
            "sources": sources or [],
        }


def begin_request(request_id):
    metrics = RequestMetrics(request_id=request_id)
    return metrics, _current_metrics.set(metrics)


def end_request(token):
    _current_metrics.reset(token)


def record_llm_call(model, operation, latency_ms, response=None, fallback=False):
    """Capture provider-reported usage from LangChain's normalized metadata."""
    metrics = _current_metrics.get()
    if not metrics:
        return
    usage = getattr(response, "usage_metadata", None) or {}
    raw_usage = getattr(response, "response_metadata", {}).get("token_usage", {}) if response else {}
    prompt = usage.get("input_tokens", raw_usage.get("prompt_tokens", 0)) or 0
    completion = usage.get("output_tokens", raw_usage.get("completion_tokens", 0)) or 0
    total = usage.get("total_tokens", raw_usage.get("total_tokens", prompt + completion)) or 0
    metrics.prompt_tokens += int(prompt)
    metrics.completion_tokens += int(completion)
    metrics.total_tokens += int(total)
    metrics.llm_latency_ms += latency_ms
    metrics.llm_calls.append({
        "operation": operation,
        "model": model,
        "latency_ms": round(latency_ms, 2),
        "prompt_tokens": int(prompt),
        "completion_tokens": int(completion),
        "total_tokens": int(total),
        "fallback": fallback,
    })
    metrics.fallback_used = metrics.fallback_used or fallback


def persist(metrics, intent=None, sources=None):
    """Write a JSON application log and a compact local SQLite audit record."""
    payload = metrics.public(intent=intent, sources=sources)
    logger.info("request_metrics=%s", json.dumps(payload, sort_keys=True))
    try:
        config.OBSERVABILITY_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(config.OBSERVABILITY_DB_PATH) as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS request_metrics (
                    request_id TEXT PRIMARY KEY, started_at TEXT NOT NULL,
                    latency_ms REAL NOT NULL, llm_latency_ms REAL NOT NULL,
                    prompt_tokens INTEGER NOT NULL, completion_tokens INTEGER NOT NULL,
                    total_tokens INTEGER NOT NULL, fallback_used INTEGER NOT NULL,
                    intent TEXT, sources_json TEXT NOT NULL, llm_calls_json TEXT NOT NULL
                )
            """)
            connection.execute("""
                INSERT OR REPLACE INTO request_metrics VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                metrics.request_id, metrics.started_at, payload["latency_ms"], payload["llm_latency_ms"],
                metrics.prompt_tokens, metrics.completion_tokens, metrics.total_tokens,
                int(metrics.fallback_used), payload["intent"], json.dumps(payload["sources"]),
                json.dumps(metrics.llm_calls),
            ))
    except sqlite3.Error as exc:
        logger.warning("Could not persist request metrics: %s", exc)
    return payload
