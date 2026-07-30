# Cost, latency, and model trade-offs

## Default request path

Most requests use local SQLite, local document retrieval, and deterministic formatting. These operations are inexpensive and usually complete in milliseconds for the supplied dataset. A trend request adds one local calculation. Web search is only used if internal retrieval has no answer.

## LLM usage

The LLM is optional rather than required for every request.

| Task | Default approach | Optional model contribution |
|---|---|---|
| Entity extraction | Rule matching and conversation context | Better parsing of aliases and mixed-language input |
| Intent routing | Deterministic rules | None required |
| Answer generation | Grounded Markdown template | More natural phrasing from retrieved evidence |
| Validation | Numeric grounding check | None required |

This design limits external latency and avoids making a simple data lookup depend on model availability. It also keeps offline tests deterministic.

## Why two model sizes

`GROQ_MODEL_SMALL` is intended for narrow extraction tasks. `GROQ_MODEL_LARGE` is reserved for the user-facing answer, where wording quality has more value. Both values are configurable in `.env`, allowing a deployment to select a lower-cost or higher-quality model without changing graph code.

## RAG trade-off

The default uses local Hugging Face embeddings, which improve semantic matching for paraphrases while avoiding a paid embedding API. The model download happens once, then inference is local. BM25 remains available as a lightweight fallback in restricted environments.

## Production direction

For a larger deployment, measure per-node latency with tracing, add a persistent vector store and checkpointer, cache frequent metadata queries, and set timeouts and rate limits for external providers. The current prototype keeps these boundaries explicit without adding operational infrastructure that is unnecessary for the assignment.
