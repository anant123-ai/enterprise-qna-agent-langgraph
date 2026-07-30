"""
FastAPI wrapper around the LangGraph agent.

Run with: uvicorn src.api:app --reload
Requires: pip install fastapi uvicorn (see requirements.txt)

Each `session_id` maps 1:1 to a LangGraph `thread_id`. Unlike the
pre-LangGraph version (which kept one `Orchestrator` object per session in
a plain dict), conversation state itself lives in the graph's
checkpointer, so this layer only needs to remember which thread_id to
pass in - it does not hold any conversational state of its own. A real
deployment would swap `MemorySaver` (see src/graph.py) for a persistent
checkpointer (e.g. `langgraph-checkpoint-postgres` / `-sqlite`) so memory
survives process restarts and works across multiple API replicas; this
API layer would not need to change at all when that swap happens.
"""
from fastapi import FastAPI
from pydantic import BaseModel

from src import config
from src.graph import GRAPH

app = FastAPI(title="Zenova Enterprise QnA Agent (LangGraph)")

_DEFAULT_SESSION = "default"


class QueryRequest(BaseModel):
    query: str
    session_id: str | None = None


@app.post("/query")
def query(req: QueryRequest):
    thread_id = req.session_id or _DEFAULT_SESSION
    graph_config = {"configurable": {"thread_id": thread_id}}
    result = GRAPH.invoke({"query": req.query}, graph_config)
    return {
        "answer": result.get("answer", ""),
        "intent": result.get("intent"),
        "entities": result.get("entities"),
        "clarification_needed": result.get("clarification_needed", False),
        "sub_agent_sources": result.get("sources", []),
    }


@app.get("/health")
def health():
    return {"status": "ok", "llm_enabled": config.LLM_ENABLED}
