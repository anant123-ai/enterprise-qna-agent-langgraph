# Request telemetry: tokens and latency

Cost and performance decisions should be based on request records, not a static
description of the graph. The API now emits a `metrics` object on every
successful `POST /query` response and writes the same aggregate record to
`data/request_metrics.sqlite`. Application logs include it as one JSON line
under the `zenova.request_metrics` logger.

No prompt, answer, session ID, API key, or other user content is logged. The
record contains only a generated request ID, execution timing, token counts,
route intent, source labels, fallback status, and per-model-call aggregates.

## Per-request record

```json
{
  "request_id": "generated UUID",
  "latency_ms": 842.16,
  "llm_latency_ms": 721.44,
  "llm_calls": [
    {"operation": "entity_extraction", "model": "...", "latency_ms": 143.11,
     "prompt_tokens": 112, "completion_tokens": 29, "total_tokens": 141, "fallback": false},
    {"operation": "answer_synthesis", "model": "...", "latency_ms": 578.33,
     "prompt_tokens": 346, "completion_tokens": 174, "total_tokens": 520, "fallback": false}
  ],
  "token_usage": {"prompt_tokens": 458, "completion_tokens": 203, "total_tokens": 661},
  "fallback_used": false,
  "intent": "lookup",
  "sources": ["structured:sales_fact"]
}
```

`latency_ms` is end-to-end graph time. `llm_latency_ms` is the sum of provider
call durations, so their difference approximates local retrieval, calculation,
validation, checkpointer, and orchestration time. Token counts are taken from
the provider response metadata; a fallback or disabled LLM is recorded with
zero tokens and `fallback: true` rather than estimated usage.

## Querying the local log

For an actual sample, run requests against the API and then inspect the local
SQLite file:

```sql
SELECT intent,
       COUNT(*) AS requests,
       ROUND(AVG(latency_ms), 2) AS avg_latency_ms,
       ROUND(AVG(total_tokens), 2) AS avg_tokens,
       SUM(fallback_used) AS fallbacks
FROM request_metrics
GROUP BY intent;
```

This produces evidence for model selection: compare token and latency
distributions by `llm_calls_json` model and operation before changing
`GROQ_MODEL_SMALL` or `GROQ_MODEL_LARGE`. Pricing is deliberately not baked
into the application because provider prices change; join exported token totals
to the current provider pricing at reporting time.

## Production direction

Keep these dimensions (request ID, model, operation, tokens, latency, fallback,
intent, and source class), but send them to centralized observability rather
than local SQLite. Add p50/p95 dashboards, provider timeouts, rate-limit
events, and a retention policy. LangSmith tracing can additionally provide
node-level prompt and tool traces when the deployment's data-governance policy
permits it.
