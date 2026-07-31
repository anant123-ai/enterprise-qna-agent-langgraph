"""
Internet Search Sub-Agent
-------------------------
In production this calls a real search API (Tavily/SerpAPI - see
docs/design_decisions.md for why Tavily is recommended: it's built
specifically for LLM agent consumption and returns cleaner, pre-summarized
results than a generic SERP API).

When `TAVILY_API_KEY` is configured, `search()` performs a live Tavily
search. Without a key (including offline tests), it returns a fixed,
clearly-labelled fallback so the graph remains runnable without network
access or credentials.
"""
import os

from src import config


def _mock_search(query):
    return [
        {
            "title": "Mocked result - no live network in this environment",
            "snippet": (
                f"This is a placeholder result for query: '{query}'. In production, "
                "replace this function body with a Tavily/SerpAPI call. Because this "
                "environment has no external network access, live web search cannot "
                "be demonstrated here - the interface and orchestrator wiring are "
                "fully implemented and ready for a real API key."
            ),
            "url": "https://example.com/mock-result",
            "source": "web_search:mock",
        }
    ]


def search(query, top_k=3):
    # Read configuration centrally so direct tool execution and graph-driven
    # execution both load the ignored local `.env` consistently.
    api_key = os.getenv("TAVILY_API_KEY") or config.TAVILY_API_KEY
    if not api_key:
        return _mock_search(query)[:top_k]

    try:
        from tavily import TavilyClient

        response = TavilyClient(api_key=api_key).search(
            query=query,
            max_results=top_k,
            search_depth="basic",
        )
        return [
            {
                "title": result["title"],
                "snippet": result.get("content", ""),
                "url": result["url"],
                "source": f"web_search:{result['url']}",
            }
            for result in response.get("results", [])
        ]
    except Exception as exc:
        fallback = _mock_search(query)[:top_k]
        fallback[0]["snippet"] += f" Live search was unavailable: {type(exc).__name__}."
        return fallback


if __name__ == "__main__":
    print(search("FMCG industry inflation trends 2025"))
