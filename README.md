# Zenova Insights — Enterprise Q&A Agent Prototype

Zenova Insights is a LangGraph-based Q&A assistant for a fictional FMCG company. It answers sales and business-review questions by combining a SQLite dataset, internal reports, optional web research, and safe calculations.

The project uses deliberately overlapping entities across sources: ZenoChips, ZenoCola, ZenoWash, regions, quarters, and product categories. This makes hybrid answers possible; for example, a sales question can include both a revenue table and relevant commentary from a business report.

## What it supports

- Structured retrieval for revenue, volume, and market share across product, category, region, and quarter
- Document RAG with citations and metadata filters
- Optional Tavily internet search when internal sources have no answer
- Trend and comparison calculations in a restricted coding tool
- Greetings, capability questions, clarification, and out-of-scope handling
- Thread-scoped conversation memory through a durable LangGraph SQLite checkpointer
- Entity typo correction, category-level hierarchy fallback, basic follow-up context, and optional multilingual LLM extraction
- Read-only, parameterized SQL queries with KPI and entity allow-lists

## Architecture

```text
User question
    ↓
Intent + entity extraction
    ↓
Structured data → document RAG → optional web search / calculation
    ↓
Grounded answer, citations, and one validation retry
```

The supervisor is an explicit `StateGraph`; each specialist is exposed as a LangChain tool. This keeps tool selection predictable and makes the execution path easy to inspect.

See [docs/architecture.md](docs/architecture.md) for node-level details.

## Quick start

```bash
pip install -r requirements.txt
python data/generate_structured_data.py
python -m pytest tests -q
```

Open `notebook/demo_queries.ipynb` for the required pre-run, end-to-end
demonstration.

The normal application path uses Groq for semantic entity extraction and grounded answer synthesis; set `GROQ_API_KEY` in `.env`. `DISABLE_LLM=true` is only for deterministic local tests or graceful provider-outage fallback, not the intended submission demo mode.

Optional settings in `.env`:

```bash
GROQ_API_KEY=...
TAVILY_API_KEY=...
HF_TOKEN=...
USE_HF_ENDPOINT=false
```

The default RAG path uses the free local Hugging Face model `sentence-transformers/all-MiniLM-L6-v2` with a persistent local Chroma collection at `data/chroma_db/`. BM25 is retained only as an offline fallback if the embedding model or Chroma cannot be loaded.

The mixed-language path was verified with: `North mein ZenoChips ka revenue
dikhao aur business context batao`. Run the opt-in check with
`RUN_LIVE_LLM_TESTS=true python -m pytest tests/test_live_multilingual.py`.

## API

```bash
uvicorn src.api:app --reload
```

```http
POST /query
{"query": "ZenoChips revenue in North", "session_id": "demo-user"}
```

`session_id` becomes the LangGraph `thread_id`, preserving follow-up context across local process restarts.

Each response also includes aggregate request `metrics`: end-to-end and LLM
latency, provider-reported token usage, model-call detail, and fallback status.
The same privacy-safe aggregate data is retained locally in
`data/request_metrics.sqlite`. See [docs/cost_latency_analysis.md](docs/cost_latency_analysis.md)
for the record format and analysis query.

The Groq path has been live-validated with a mixed Hindi-English lookup for
ZenoChips in North: both extraction and answer synthesis completed without a
fallback, returning grounded structured data and internal-report context.

## Live validation example

The following request was executed against the running API using the configured
Groq models:

```http
POST /query
{"query":"North mein ZenoChips ka revenue dikhao aur business context batao","session_id":"live-demo"}
```

It returned the ZenoChips/North revenue table for 2023-Q4 through 2025-Q1,
grounded Hindi-English business context from an internal report, and no model
fallback. The measured request latency was **5,580.20 ms**; total model usage
was **1,077 tokens** across entity extraction and answer synthesis. The full
request, response, sources, and per-model metrics are recorded in
[docs/cost_latency_analysis.md](docs/cost_latency_analysis.md#full-request-and-response).

## Project structure

```text
data/
  structured/zenova.db          synthetic sales dataset
  unstructured/                 internal FMCG reports
  generate_structured_data.py   reproducible data generator
src/
  graph.py                      LangGraph supervisor and routing
  state.py                      graph state and conversation history fields
  tools.py                      LangChain interfaces for the specialists
  agents/                       structured, RAG, search, and calculation logic
  api.py                        FastAPI wrapper
  config.py                     environment-backed service configuration
  llm_client.py                 Groq extraction and answer-synthesis client
  telemetry.py                  per-request token and latency measurement
docs/                           architecture, decisions, coverage, and telemetry evidence
notebook/demo_queries.ipynb     pre-run example questions and answers
tests/                          offline regression tests and opt-in live LLM checks
```

## Submission notes

This is a prototype, not a production deployment. The supplied data is synthetic; local SQLite memory is not suitable for multi-replica production; and live web services require their own credentials. These trade-offs are documented in [docs/design_decisions.md](docs/design_decisions.md) and [docs/cost_latency_analysis.md](docs/cost_latency_analysis.md).

## Future enhancements

Groq is the selected inference provider for this prototype. Model names can be
configured through `GROQ_MODEL_SMALL` and `GROQ_MODEL_LARGE`, but the current
client is intentionally Groq-specific. A production evolution would introduce
adapters for OpenAI-compatible and local inference endpoints (for example,
OpenAI, Ollama, or vLLM), followed by native adapters for providers with
different APIs such as Anthropic, Gemini, and Amazon Bedrock. These
integrations would retain the same grounded LangGraph workflow and
deterministic safeguards.

The implementation would keep `src/graph.py` provider-independent and add a
small provider interface beneath `src/llm_client.py`. Each adapter would return
the same normalized result (`content`, model name, input/output token counts,
and latency), allowing the existing telemetry and fallback behavior to remain
consistent. An `LLM_PROVIDER` setting would select the adapter. A generic
OpenAI-compatible adapter would cover OpenAI, Ollama, and vLLM; providers with
different APIs would use dedicated adapters. Structured entity extraction
would retain the current JSON validation and deterministic fallback across all
providers.
