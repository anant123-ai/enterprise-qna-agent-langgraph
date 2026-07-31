# Design decisions

## Why LangGraph and LangChain

LangGraph is used for the overall workflow because the request path has clear states: understand the question, retrieve evidence, calculate when necessary, validate, and respond. LangChain is used at the tool and RAG boundaries: document chunks use LangChain `Document` objects and splitters, and each specialist is a LangChain tool.

## Explicit routing

The graph routes by intent instead of using a free-running tool-calling loop. A business-data question should reliably use approved internal sources, and a trend question should reliably use the calculation tool. This also makes the behavior easier to test and explain.

## Structured data safety

The model never writes SQL. The structured agent accepts only the supported KPIs, validates entities against dimension tables, uses `?` parameters, and opens the database read-only. A production version would additionally use a dedicated database role, query limits, and audit logging.

## RAG approach

Reports are Markdown files with simple metadata. They are loaded as LangChain documents, split into chunks, embedded with the free local Hugging Face model `sentence-transformers/all-MiniLM-L6-v2`, and stored in a persistent local Chroma collection. BM25 is retained as a fallback for restricted environments.

## Model usage

Groq is the selected provider for the normal configured request path. The smaller model assists with entity extraction and the larger model composes the final response from retrieved evidence. Deterministic extraction and templated output provide resilience when the provider is unavailable and keep automated tests repeatable.

## Source priority

Internal structured data and reports take priority over internet search. The web tool is only called when internal retrieval has no relevant result. This avoids mixing public information into answers that should be based on company data.

## Known limits

- Conversation memory persists across local process restarts through the SQLite
  checkpointer, but it is not a shared backend for multi-replica deployments.
- Multilingual extraction benefits from the configured LLM; offline matching is English-focused.
- The product hierarchy is intentionally small and does not yet support SKU-to-brand rollups.
- The document corpus is a compact prototype corpus, not an enterprise-scale vector index.
