"""LangChain RAG sub-agent for Zenova's internal business reports.

The pipeline loads Markdown reports, keeps their front matter as metadata,
splits them into retrievable chunks, creates free local Hugging Face
embeddings, and stores vectors in a local Chroma collection.
"""
from pathlib import Path

from langchain_core.documents import Document
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter

DOCS_DIR = Path(__file__).resolve().parents[2] / "data" / "unstructured"
CHROMA_DIR = Path(__file__).resolve().parents[2] / "data" / "chroma_db"
_EMBEDDINGS_AVAILABLE = True


def _parse_front_matter(text):
    """Small parser for the controlled front matter used by demo reports."""
    meta = {}
    if text.startswith("---"):
        end = text.find("---", 3)
        if end != -1:
            for line in text[3:end].strip().splitlines():
                if ":" in line:
                    key, value = line.split(":", 1)
                    meta[key.strip()] = value.strip().strip("[]")
    return meta


class DocStore:
    def __init__(self, docs_dir=DOCS_DIR):
        global _EMBEDDINGS_AVAILABLE
        self.documents = []
        for path in sorted(Path(docs_dir).glob("*.md")):
            raw = path.read_text(encoding="utf-8")
            meta = _parse_front_matter(raw)
            body = raw.split("---", 2)[-1].strip() if raw.startswith("---") else raw
            self.documents.append(
                Document(
                    page_content=body,
                    metadata={
                        "doc_id": meta.get("doc_id", path.stem),
                        "title": meta.get("title", path.stem),
                        "tags": meta.get("tags", ""),
                        "date": meta.get("date", ""),
                        "path": str(path),
                    },
                )
            )

        splitter = RecursiveCharacterTextSplitter(chunk_size=700, chunk_overlap=100)
        self.chunks = splitter.split_documents(self.documents)
        self.vector_store = None
        self.lexical_retriever = None
        self.retriever_name = "huggingface"
        try:
            if not _EMBEDDINGS_AVAILABLE:
                raise RuntimeError("Embedding model was unavailable earlier in this process")
            # Downloads a small open-source model on first use, then runs
            # locally. No Hugging Face token or paid embedding API is needed.
            embeddings = HuggingFaceEmbeddings(
                model_name="sentence-transformers/all-MiniLM-L6-v2",
                model_kwargs={"device": "cpu"},
                encode_kwargs={"normalize_embeddings": True},
            )
            from langchain_chroma import Chroma

            self.vector_store = Chroma(
                collection_name="zenova_reports",
                embedding_function=embeddings,
                persist_directory=str(CHROMA_DIR),
            )
            chunk_ids = [f"{chunk.metadata['doc_id']}:{index}" for index, chunk in enumerate(self.chunks)]
            existing_ids = set(self.vector_store.get(ids=chunk_ids, include=[]).get("ids", []))
            missing_docs = [chunk for chunk, chunk_id in zip(self.chunks, chunk_ids) if chunk_id not in existing_ids]
            missing_ids = [chunk_id for chunk_id in chunk_ids if chunk_id not in existing_ids]
            if missing_docs:
                self.vector_store.add_documents(missing_docs, ids=missing_ids)
            self.retriever_name = "huggingface_chroma"
        except Exception:
            # BM25 keeps the demo usable in restricted/offline environments.
            _EMBEDDINGS_AVAILABLE = False
            self.retriever_name = "bm25_fallback"
            try:
                from langchain_community.retrievers import BM25Retriever
                self.lexical_retriever = BM25Retriever.from_documents(self.chunks)
                self.lexical_retriever.k = min(12, len(self.chunks))
            except (ImportError, ModuleNotFoundError):
                self.retriever_name = "lexical_fallback"
                self.lexical_retriever = None

    @staticmethod
    def _matches_filters(document, filter_tag, filter_after_date):
        meta = document.metadata
        if filter_tag and filter_tag.lower() not in meta["tags"].lower():
            return False
        if filter_after_date and meta["date"] < filter_after_date:
            return False
        return True

    def retrieve(self, query, top_k=3, filter_tag=None, filter_after_date=None):
        """Retrieve LangChain Document chunks with metadata filtering."""
        def metadata_filter(document):
            return self._matches_filters(document, filter_tag, filter_after_date)

        if self.vector_store:
            retrieved = [
                # The prototype corpus is intentionally small. Retrieve every
                # chunk before applying tag/recency rules so a relevant
                # metadata-filtered document cannot be lost below a global
                # top-k cutoff.
                document for document in self.vector_store.similarity_search(query, k=len(self.chunks))
                if metadata_filter(document)
            ]
        elif self.lexical_retriever:
            retrieved = [
                document for document in self.lexical_retriever.invoke(query)
                if metadata_filter(document)
            ]
        else:
            terms = set(query.lower().split())
            retrieved = sorted(
                (doc for doc in self.chunks if metadata_filter(doc)),
                key=lambda doc: len(terms.intersection(doc.page_content.lower().split())),
                reverse=True,
            )[: max(top_k * 3, 6)]

        results, seen_doc_ids = [], set()
        for document in retrieved:
            meta = document.metadata
            if meta["doc_id"] in seen_doc_ids:
                continue
            seen_doc_ids.add(meta["doc_id"])
            results.append(
                {
                    "doc_id": meta["doc_id"],
                    "title": meta["title"],
                    "date": meta["date"],
                    "snippet": " ".join(document.page_content.split())[:400],
                    "source": f"unstructured:{meta['doc_id']} ({meta['title']})",
                }
            )
            if len(results) == top_k:
                break
        return results
