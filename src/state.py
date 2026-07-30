"""Shared LangGraph state for one conversation thread."""
import operator
from typing import Annotated, Any, Optional, TypedDict

from langgraph.graph.message import add_messages


class AgentState(TypedDict, total=False):
    # --- accumulating across the whole conversation (thread) ---
    messages: Annotated[list, add_messages]
    entities_history: Annotated[list[dict], operator.add]

    # --- scratch fields, fresh each turn ---
    query: str
    entities: dict
    intent: str
    structured_result: Optional[dict]
    unstructured_docs: Optional[list]
    sub_results: dict[str, Any]
    answer: str
    validation_valid: bool
    validation_reason: str
    retry_count: int
    clarification_needed: bool
    sources: list

    # comparison-path scratch
    comparison_targets: list
    comparison_dimension: Optional[str]
