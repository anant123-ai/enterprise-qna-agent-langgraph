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
python -m src.orchestrator
python -m pytest tests -q
```

The application works without credentials using deterministic routing and offline document retrieval. To enable the Groq model, set `GROQ_API_KEY` in `.env`. To run tests without any LLM calls, set `DISABLE_LLM=true`.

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

```json
POST /query
{"query": "ZenoChips revenue in North", "session_id": "demo-user"}
```

`session_id` becomes the LangGraph `thread_id`, preserving follow-up context across local process restarts.

## Project structure

```text
data/
  structured/zenova.db          synthetic sales dataset
  unstructured/                 internal FMCG reports
  generate_structured_data.py   reproducible data generator
src/
  graph.py                      LangGraph supervisor and routing
  tools.py                      LangChain interfaces for the specialists
  agents/                       structured, RAG, search, and calculation logic
  api.py                        FastAPI wrapper
docs/                           architecture, decisions, trade-offs, coverage
notebook/demo_queries.ipynb     pre-run example questions and answers
tests/                          offline regression tests
```

## Submission notes

This is a prototype, not a production deployment. The supplied data is synthetic; local SQLite memory is not suitable for multi-replica production; and live web services require their own credentials. These trade-offs are documented in [docs/design_decisions.md](docs/design_decisions.md) and [docs/cost_latency_analysis.md](docs/cost_latency_analysis.md).
