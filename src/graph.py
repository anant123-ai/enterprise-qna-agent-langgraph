"""Explicit, inspectable LangGraph supervisor for the Zenova QnA prototype."""
import json
import re
import sqlite3

from langchain_core.messages import AIMessage, HumanMessage
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph

from src import config, llm_client
from src.state import AgentState
from src.tools import (compare_series_tool, document_retrieval_tool,
                       rank_entities_tool, structured_data_tool,
                       structured_metadata_tool, web_search_tool)

PRODUCTS = ["ZenoChips", "ZenoBar", "ZenoCola", "ZenoJuice", "ZenoWash"]
REGIONS = ["North", "South", "East", "West"]
CATEGORIES = ["Snacks", "Beverages", "Home Care"]
KPIS = ["revenue", "volume", "market share"]


def _tool(tool, args):
    """Invoke every specialist through its LangChain Tool interface."""
    return tool.invoke(args)


def _rule_entities(query):
    text = query.lower()
    product = next((x for x in PRODUCTS if x.lower() in text), None)
    region = next((x for x in REGIONS if x.lower() in text), None)
    category = next((x for x in CATEGORIES if x.lower() in text), None)
    match = re.search(r"20\d{2}\s*[- ]?q[1-4]", text)
    quarter = match.group(0).upper().replace(" ", "-") if match else None
    return {"product": product, "region": region, "category": category, "quarter": quarter,
            "kpi": next((x for x in KPIS if x in text), "revenue")}


def _extract_entities(query):
    """Optional small-model extraction, with an offline deterministic fallback."""
    fallback = _rule_entities(query)
    extracted = llm_client.complete_json(
        "Extract JSON fields product, region, category, quarter, kpi. Products: ZenoChips, ZenoBar, ZenoCola, ZenoJuice, ZenoWash. Regions: North, South, East, West. Categories: Snacks, Beverages, Home Care. KPIs: revenue, volume, market share. Understand Hindi, English, and mixed language.", query)
    if not isinstance(extracted, dict):
        return fallback
    for key, allowed in (("product", PRODUCTS), ("region", REGIONS), ("category", CATEGORIES), ("kpi", KPIS)):
        value = extracted.get(key)
        found = next((x for x in allowed if str(x).lower() == str(value).lower()), None)
        fallback[key] = found or fallback[key]
    # A period changes the SQL result materially, so accept it only when it
    # was explicitly written in the user's message. Small extraction models
    # can otherwise infer a document's Q1 and accidentally filter out all
    # sales rows. `_rule_entities` already canonicalizes YYYY-QN safely.
    return fallback


def _classify_intent(query, entities):
    """Intent validation happens before the graph calls any retrieval node."""
    text = query.lower().strip()
    if re.search(r"^(hi|hello|hey|namaste)\b", text): return "greeting"
    if any(x in text for x in ["what can you", "help me", "capabilities"]): return "capability"
    if any(x in text for x in ["weather", "recipe", "poem", "movie"]): return "out_of_scope"
    if any(x in text for x in ["available", "metadata", "what products", "what kpi", "what data"]) and not entities["product"]: return "metadata"
    if " vs " in text or any(x in text for x in ["compare ", "highest", "rank"]): return "comparison"
    if any(x in text for x in ["trend", "growth", "qoq", "quarter over quarter"]): return "trend"
    if entities.get("product") or entities.get("region") or entities.get("category") or any(x in text for x in KPIS): return "lookup"
    return "ambiguous" if any(x in text for x in ["number", "sales", "performance", "tell me more", "more"]) else "out_of_scope"


def _source_labels(results):
    labels, structured = [], results.get("structured", {})
    if structured.get("rows"): labels.append(structured.get("source", "structured:sales_fact"))
    for group in ("unstructured", "web"):
        labels.extend(x["source"] for x in results.get(group, []) if x.get("source"))
    return list(dict.fromkeys(labels))


def node_ingest(state):
    return {"query": state.get("query", "").strip(), "messages": [HumanMessage(content=state.get("query", ""))], "sub_results": {}, "retry_count": 0, "clarification_needed": False}


def node_understand(state):
    entities = _extract_entities(state["query"])
    if state.get("entities_history") and any(x in state["query"].lower() for x in ["what about", "same", "there"]):
        prior = state["entities_history"][-1]
        for key in entities:
            if not entities[key]: entities[key] = prior.get(key)
    return {"entities": entities, "intent": _classify_intent(state["query"], entities)}


def route_after_understand(state):
    return {"greeting": "greeting", "capability": "capability", "out_of_scope": "out_of_scope", "metadata": "metadata", "ambiguous": "clarify", "comparison": "comparison"}.get(state["intent"], "structured")


def node_structured(state):
    e = state["entities"]
    return {"sub_results": {"structured": _tool(structured_data_tool, {"product": e["product"], "region": e["region"], "category": e["category"], "quarter": e["quarter"], "kpi": e["kpi"]})}}


def node_unstructured(state):
    recent = "2024-01-01" if "recent" in state["query"].lower() else None
    return {"sub_results": {**state.get("sub_results", {}), "unstructured": _tool(document_retrieval_tool, {"query": state["query"], "top_k": 3, "filter_after_date": recent})}}


def route_after_retrieval(state):
    r = state.get("sub_results", {})
    return "retrieve_web" if not r.get("structured", {}).get("rows") and not r.get("unstructured") else "maybe_coding_gate"


def node_web(state):
    return {"sub_results": {**state.get("sub_results", {}), "web": _tool(web_search_tool, {"query": state["query"], "top_k": 3})}}


def route_coding(state):
    rows = state.get("sub_results", {}).get("structured", {}).get("rows", [])
    return "coding" if state.get("intent") == "trend" and rows else "synthesize"


def node_coding(state):
    return {"sub_results": {**state.get("sub_results", {}), "coding": _tool(compare_series_tool, {"rows": state["sub_results"]["structured"]["rows"]})}}


def _table(rows, kpi):
    unit = " INR lakh" if kpi == "revenue" else ("%" if kpi == "market share" else " units")
    lines = [f"| Product | Region | Quarter | {kpi.title()} |", "|---|---|---|---:|"]
    return "\n".join(lines + [f"| {p} | {r} | {q} | {v:,.2f}{unit} |" for p, r, q, v in rows])


def _rule_answer(state):
    results = state.get("sub_results", {})
    parts, structured = [], results.get("structured", {})
    if structured.get("rows"): parts.append(_table(structured["rows"], structured.get("kpi", "revenue")))
    coding = results.get("coding", {})
    if coding.get("overall_change_pct") is not None: parts.append(f"**Trend:** overall change is {coding['overall_change_pct']:+.2f}%.")
    if results.get("unstructured"): parts.append("**Internal document context:** " + " ".join(f"{d['snippet']} [{d['source']}]" for d in results["unstructured"][:2]))
    if results.get("web") and not parts: parts.append("No matching internal source was found. " + results["web"][0]["snippet"])
    if not parts: return "I could not find matching internal data. Ask what data is available, or name a product, region, KPI, and period."
    sources = _source_labels(results)
    return "\n\n".join(parts) + ("\n\n**Sources:** " + ", ".join(sources) if sources else "")


def node_synthesize(state):
    fallback = _rule_answer(state)
    evidence = fallback
    answer = llm_client.complete(
        """You are a concise FMCG business analyst. Answer the user's
        question using only the grounded evidence below. Do not repeat or
        describe an Entities/Results/JSON structure. Do not invent a period,
        number, or source. Preserve every available structured number and
        source label. Use a markdown table for sales data and a short,
        evidence-backed explanation from internal documents.""",
        f"User question: {state['query']}\n\nGrounded evidence:\n{evidence}",
        max_tokens=900,
    ) or fallback
    return {"answer": answer, "sources": _source_labels(state.get("sub_results", {}))}


def _validate_answer_rule_based(answer, sub_results):
    if not answer.strip(): return False, "empty answer"
    rows = sub_results.get("structured", {}).get("rows", [])
    if rows and not any(str(row[3]) in answer or f"{row[3]:,.2f}" in answer for row in rows): return False, "structured values missing"
    return True, "grounded"


def node_validate(state):
    valid, reason = _validate_answer_rule_based(state.get("answer", ""), state.get("sub_results", {}))
    return {"validation_valid": valid, "validation_reason": reason}


def route_validate(state): return "retry" if not state["validation_valid"] and state.get("retry_count", 0) < 1 else "finalize"
def node_retry(state): return {"retry_count": state.get("retry_count", 0) + 1}

def _direct(answer, intent, clarification=False): return {"answer": answer, "intent": intent, "clarification_needed": clarification, "sources": []}
def node_greeting(state): return _direct("Hello — I’m Zenova Insights. I analyse FMCG sales, internal reports, trends, comparisons and data availability.", "greeting")
def node_capability(state): return _direct("I can analyse Zenova product, region, revenue, volume and market-share data; retrieve internal reports; calculate trends; and show metadata.", "capability")
def node_out_of_scope(state): return _direct("I’m scoped to Zenova FMCG business data and related market research. Ask about products, regions, KPIs, reports, or available data.", "out_of_scope")
def node_clarify(state): return _direct("Could you specify a product or region, plus KPI and period? Example: ‘ZenoChips revenue in North for 2025-Q1.’", "ambiguous", True)

def node_metadata(state):
    m = _tool(structured_metadata_tool, {})
    return _direct(f"**Available data**\n\n- Products: {', '.join(m['products'])}\n- Categories: {', '.join(m['categories'])}\n- Regions: {', '.join(m['regions'])}\n- Periods: {', '.join(m['quarters'])}\n- KPIs: {', '.join(m['kpis'])}", "metadata")

def node_comparison(state):
    products = [x for x in PRODUCTS if x.lower() in state["query"].lower()]
    pairs = []
    for product in products:
        result = _tool(structured_data_tool, {"product": product, "kpi": state["entities"]["kpi"]})
        pairs.append((product, sum(row[3] for row in result.get("rows", []))))
    if len(pairs) < 2: return _direct("Please name at least two products to compare, e.g. ‘ZenoChips vs ZenoCola revenue.’", "comparison", True)
    ranked = _tool(rank_entities_tool, {"entity_value_pairs": pairs})
    body = "\n".join(f"| {name} | {value:,.2f} INR lakh |" for name, value in ranked)
    return {"answer": "| Product | Total Revenue |\n|---|---:|\n" + body + "\n\n**Source:** structured:sales_fact", "intent": "comparison", "sources": ["structured:sales_fact"]}

def node_finalize(state): return {"messages": [AIMessage(content=state.get("answer", ""))], "entities_history": [state.get("entities", {})]}


def build_graph():
    graph = StateGraph(AgentState)
    nodes = {"ingest": node_ingest, "understand": node_understand, "greeting": node_greeting, "capability": node_capability, "out_of_scope": node_out_of_scope, "metadata": node_metadata, "clarify": node_clarify, "comparison": node_comparison, "structured": node_structured, "unstructured": node_unstructured, "retrieve_web": node_web, "maybe_coding_gate": lambda state: {}, "coding": node_coding, "synthesize": node_synthesize, "validate": node_validate, "retry": node_retry, "finalize": node_finalize}
    for name, node in nodes.items(): graph.add_node(name, node)
    graph.add_edge(START, "ingest"); graph.add_edge("ingest", "understand")
    graph.add_conditional_edges("understand", route_after_understand)
    for name in ["greeting", "capability", "out_of_scope", "metadata", "clarify", "comparison"]: graph.add_edge(name, "finalize")
    graph.add_edge("structured", "unstructured")
    graph.add_conditional_edges("unstructured", route_after_retrieval)
    graph.add_edge("retrieve_web", "synthesize")
    graph.add_conditional_edges("maybe_coding_gate", route_coding)
    graph.add_edge("coding", "synthesize"); graph.add_edge("synthesize", "validate")
    graph.add_conditional_edges("validate", route_validate)
    graph.add_edge("retry", "synthesize"); graph.add_edge("finalize", END)
    # Keep the connection alive for the process lifetime; the SQLite-backed
    # checkpointer persists LangGraph state across process restarts.
    connection = sqlite3.connect(config.MEMORY_DB_PATH, check_same_thread=False)
    return graph.compile(checkpointer=SqliteSaver(connection))


GRAPH = build_graph()

def source_labels(messages):
    """Compatibility helper for API callers that inspect graph messages."""
    return list(dict.fromkeys(re.findall(r"(?:structured|unstructured|web_search):[^'\"\],}\n]+", "\n".join(str(getattr(x, "content", "")) for x in messages))))
