"""LangChain tool definitions used by the LangGraph supervisor."""
from langchain_core.tools import tool

from src.agents import coding_agent, search_agent, structured_agent, unstructured_agent

_doc_store = unstructured_agent.DocStore()


@tool
def structured_data_tool(
    product: str | None = None,
    region: str | None = None,
    category: str | None = None,
    quarter: str | None = None,
    kpi: str = "revenue",
) -> dict:
    """Query Zenova's structured sales fact table (SQLite, read-only) for
    revenue, volume, or market share, optionally filtered by product,
    region, and quarter. Product/region are fuzzy-matched against the
    known catalog (typo/alias correction) before the query runs; SQL is
    always parameterized, never built from raw user text."""
    return structured_agent.query_sales(product=product, region=region, category=category, quarter=quarter, kpi=kpi)


@tool
def structured_metadata_tool() -> dict:
    """List the products, regions, quarters, and KPIs available in the
    structured sales dataset. Use this for metadata/discovery questions
    ('what products do you have data for?')."""
    return structured_agent.list_metadata()


@tool
def document_retrieval_tool(
    query: str, top_k: int = 3, filter_tag: str | None = None, filter_after_date: str | None = None
) -> list:
    """Retrieve the most relevant passages from Zenova's internal business
    review documents (markdown reports) via BM25 or optional embeddings, with
    source citations. Supports filtering by tag and by recency
    (filter_after_date as YYYY-MM-DD)."""
    return _doc_store.retrieve(
        query, top_k=top_k, filter_tag=filter_tag, filter_after_date=filter_after_date
    )


@tool
def web_search_tool(query: str, top_k: int = 3) -> list:
    """Search the public web for information outside Zenova's internal
    datasets and documents. Used as a fallback when internal structured
    and unstructured retrieval both return nothing - internal enterprise
    data always takes precedence over the open web."""
    return search_agent.search(query, top_k=top_k)


@tool
def compare_series_tool(rows: list) -> dict:
    """Given a time-ordered list of (product, region, quarter, value) rows,
    compute quarter-over-quarter and overall percentage change. Used for
    temporal/trend questions so the graph never asks an LLM to do
    arithmetic on retrieved figures."""
    return coding_agent.compare_series(rows)


@tool
def rank_entities_tool(entity_value_pairs: list, top_k: int | None = None) -> list:
    """Rank a list of (entity_name, total_value) pairs descending. Used for
    'X vs Y' comparison questions across products or regions."""
    return coding_agent.rank_entities(entity_value_pairs, top_k=top_k)


ALL_TOOLS = [
    structured_data_tool,
    structured_metadata_tool,
    document_retrieval_tool,
    web_search_tool,
    compare_series_tool,
    rank_entities_tool,
]
