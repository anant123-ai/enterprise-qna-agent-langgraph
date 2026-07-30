# Architecture

## Request flow

```text
START → ingest → understand
                    ├─ greeting / capability / metadata / clarification → finalize
                    ├─ comparison → finalize
                    └─ structured retrieval → document RAG
                                                ├─ no internal result → web search → synthesize
                                                └─ result → trend calculation when needed → synthesize
                                                                                         ↓
                                                                                validate → retry once → finalize
```

`src/graph.py` defines this workflow as a LangGraph `StateGraph`. The state carries the current query, extracted entities, tool results, answer, and a small entity history. LangGraph's SQLite checkpointer stores state by `thread_id`, enabling follow-up questions across local process restarts.

## Specialists

| Specialist | Implementation | Purpose |
|---|---|---|
| Structured data | `structured_data_tool` | Read-only SQLite queries for revenue, volume, and market share by product, category, region, and quarter |
| Document RAG | `document_retrieval_tool` | Chunked LangChain documents, local Hugging Face embeddings, persistent Chroma, and BM25 fallback |
| Internet search | `web_search_tool` | Tavily search only when internal sources return nothing |
| Coding | `compare_series_tool`, `rank_entities_tool` | Fixed calculations for trends and rankings; no arbitrary code execution |

The tools are defined with LangChain's `@tool` decorator in `src/tools.py`. The graph invokes them directly rather than asking an LLM to choose tools at every step. That makes the route stable, less expensive, and straightforward to test.

## Retrieval and grounding

For data questions, the graph queries both the structured source and internal reports. Structured results become a unit-aware Markdown table. Document results contain snippets and source labels. The answer stage receives only these tool results. A lightweight validator checks that retrieved numeric values are present in the answer and retries the synthesis once if needed.

## Security controls

The structured agent opens SQLite in read-only mode, uses parameterized values, limits selectable KPIs, and validates product/region values against the dimensions before querying. The calculation agent only accepts structured lists supplied by the graph.

## Deployment boundary

The API maps `session_id` to a LangGraph `thread_id`. The SQLite checkpointer is suitable for a local demo; a managed Postgres checkpointer should replace it in a multi-process deployment. Tavily is an optional integration and is disabled unless its environment variable is configured.
