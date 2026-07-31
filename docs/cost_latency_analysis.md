# Request telemetry: tokens and latency

Cost and performance decisions should be based on request records, not a static
description of the graph. The API now emits a `metrics` object on every
successful `POST /query` response and writes the same aggregate record to
`data/request_metrics.sqlite`. The `zenova.request_metrics` logger emits the
same record as one JSON line when INFO-level application logging is enabled.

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

## Live validation observation

A single live Groq request was run with the mixed Hindi-English query
`North mein ZenoChips ka revenue dikhao aur business context batao`. It used
the normal lookup path, returned structured sales data plus internal-report
context, and did not fall back to deterministic generation.

| Measure | Observed value |
|---|---:|
| End-to-end latency | 5,580.20 ms |
| Total LLM latency | 3,545.47 ms |
| Entity extraction | 2,021.20 ms / 235 tokens |
| Answer synthesis | 1,524.26 ms / 842 tokens |
| Total token usage | 1,077 tokens |
| Fallback used | No |

This is a validation sample, not a performance benchmark. Use the persisted
request records to calculate averages and percentiles over a representative
workload.

### Full request and response

Request body sent to `POST /query`:

```json
{
  "query": "North mein ZenoChips ka revenue dikhao aur business context batao",
  "session_id": "live-demo"
}
```

Successful response:

```json
{
  "answer": "| Product | Region | Quarter | Revenue |\n|---|---|---|---:|\n| ZenoChips | North | 2023-Q4 | 88.64 INR lakh |\n| ZenoChips | North | 2024-Q1 | 145.43 INR lakh |\n| ZenoChips | North | 2024-Q2 | 95.18 INR lakh |\n| ZenoChips | North | 2024-Q3 | 108.49 INR lakh |\n| ZenoChips | North | 2024-Q4 | 149.01 INR lakh |\n| ZenoChips | North | 2025-Q1 | 175.18 INR lakh |\n\nZenoChips ka revenue North mein badh raha hai, jiske pichhe 2025-Q1 mein Snacks category ka accha pradarshan hai, jo Beverages category se aage hai, jaise ki **unstructured:doc_004 (Category Comparative Note - Snacks vs Beverages, Q1 2025)** mein bataya gaya hai.",
  "session_id": "live-demo",
  "intent": "lookup",
  "entities": {
    "product": "ZenoChips",
    "region": "North",
    "category": "Snacks",
    "quarter": null,
    "kpi": "revenue"
  },
  "clarification_needed": false,
  "sub_agent_sources": [
    "structured:sales_fact",
    "unstructured:doc_004 (Category Comparative Note - Snacks vs Beverages, Q1 2025)",
    "unstructured:doc_003 (ZenoWash Portfolio Review - All Regions FY2024)",
    "unstructured:doc_001 (Zenova Q1 2025 Regional Business Review - North)"
  ],
  "metrics": {
    "request_id": "e8c37d0a-ad25-4504-a248-91cffaed3d39",
    "latency_ms": 5580.2,
    "llm_latency_ms": 3545.47,
    "llm_calls": [
      {
        "operation": "entity_extraction",
        "model": "llama-3.1-8b-instant",
        "latency_ms": 2021.2,
        "prompt_tokens": 164,
        "completion_tokens": 71,
        "total_tokens": 235,
        "fallback": false
      },
      {
        "operation": "answer_synthesis",
        "model": "llama-3.3-70b-versatile",
        "latency_ms": 1524.26,
        "prompt_tokens": 611,
        "completion_tokens": 231,
        "total_tokens": 842,
        "fallback": false
      }
    ],
    "token_usage": {
      "prompt_tokens": 775,
      "completion_tokens": 302,
      "total_tokens": 1077
    },
    "fallback_used": false,
    "intent": "lookup",
    "sources": [
      "structured:sales_fact",
      "unstructured:doc_004 (Category Comparative Note - Snacks vs Beverages, Q1 2025)",
      "unstructured:doc_003 (ZenoWash Portfolio Review - All Regions FY2024)",
      "unstructured:doc_001 (Zenova Q1 2025 Regional Business Review - North)"
    ]
  }
}
```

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
