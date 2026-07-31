"""
FastAPI wrapper around the LangGraph agent.

Run with: uvicorn src.api:app --reload
Requires: pip install fastapi uvicorn (see requirements.txt)

Each `session_id` maps 1:1 to a LangGraph `thread_id`. Unlike the
pre-LangGraph version (which kept one `Orchestrator` object per session in
a plain dict), conversation state itself lives in the graph's
checkpointer, so this layer only needs to remember which thread_id to
pass in - it does not hold any conversational state of its own. A real
The prototype uses a persistent local SQLite checkpointer, so conversation
memory survives local process restarts. A production multi-replica deployment
would use a shared checkpointer such as LangGraph Postgres.
"""
import logging
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from src import config
from src.graph import GRAPH
from src import telemetry

app = FastAPI(title="Zenova Enterprise QnA Agent (LangGraph)")
logger = logging.getLogger(__name__)


class QueryRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2_000)
    session_id: str | None = Field(default=None, max_length=128)


class QueryResponse(BaseModel):
    answer: str
    session_id: str
    intent: str | None = None
    entities: dict | None = None
    clarification_needed: bool = False
    sub_agent_sources: list[str] = []
    metrics: dict | None = None


@app.post("/query", response_model=QueryResponse)
def query(req: QueryRequest):
    question = req.query.strip()
    if not question:
        raise HTTPException(status_code=422, detail="query must not be blank")

    # Never put unrelated anonymous callers into one shared conversation.
    thread_id = req.session_id.strip() if req.session_id and req.session_id.strip() else str(uuid4())
    graph_config = {"configurable": {"thread_id": thread_id}}
    request_id = str(uuid4())
    metrics, metrics_token = telemetry.begin_request(request_id)
    try:
        result = GRAPH.invoke({"query": question}, graph_config)
    except Exception as exc:  # Avoid returning internal provider or database details.
        logger.exception("Graph invocation failed for thread %s", thread_id)
        raise HTTPException(status_code=503, detail="The Q&A service is temporarily unavailable") from exc
    finally:
        telemetry.end_request(metrics_token)
    request_metrics = telemetry.persist(
        metrics, intent=result.get("intent"), sources=result.get("sources", [])
    )
    return {
        "answer": result.get("answer", ""),
        "session_id": thread_id,
        "intent": result.get("intent"),
        "entities": result.get("entities"),
        "clarification_needed": result.get("clarification_needed", False),
        "sub_agent_sources": result.get("sources", []),
        "metrics": request_metrics,
    }


@app.get("/health")
def health():
    return {
        "status": "ok",
        "llm_enabled": config.LLM_ENABLED,
        "web_search_configured": bool(config.TAVILY_API_KEY),
        "memory_backend": "sqlite",
    }
