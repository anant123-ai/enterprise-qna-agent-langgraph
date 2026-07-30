"""Small convenience wrapper around the LangGraph supervisor."""
import uuid

from src.graph import GRAPH


class Orchestrator:
    def __init__(self, thread_id=None):
        self.thread_id = thread_id or str(uuid.uuid4())
        self.config = {"configurable": {"thread_id": self.thread_id}}

    def handle(self, query):
        result = GRAPH.invoke({"query": query}, self.config)
        return {
            "answer": result.get("answer", "I could not generate an answer."),
            "intent": result.get("intent", "unknown"),
            "entities": result.get("entities", {}),
            "clarification_needed": result.get("clarification_needed", False),
            "sub_agent_sources": result.get("sources", []),
        }


if __name__ == "__main__":
    demo = Orchestrator(thread_id="readme-demo")
    for question in ["What products are available?", "ZenoChips revenue in North", "What about South?", "Show me the trend for ZenoCola"]:
        print(f"\n> {question}\n{demo.handle(question)['answer']}")
