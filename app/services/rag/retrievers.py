import re
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field
from rank_bm25 import BM25Okapi

from app.core.logger import get_logger
from app.services.rag.ingestion import get_chroma_collection, get_embeddings_client

logger = get_logger("app.services.rag.retrievers")


class RetrievedChunk(BaseModel):
    """
    Standardized chunk returned by both Dense (vector) and Sparse (BM25) retrievers.
    Using one shared model makes RRF merging and reranking clean and type-safe.
    """
    chunk_id: str
    text: str
    metadata: Dict[str, Any] = Field(default_factory=dict)
    score: float
    source: str  # "dense", "sparse", "rrf", or "reranked"


def tokenize(text: str) -> List[str]:
    """
    Lowercase tokenizer that keeps technical tokens intact (e.g. 'c++', 'java', 'sap-c02', '3.13').
    """
    return re.findall(r"[a-zA-Z0-9_+#.-]+", text.lower())


def dense_search(
    query: str,
    candidate_id: str,
    top_k: int = 10,
    persist_directory: Optional[str] = None,
) -> List[RetrievedChunk]:
    """
    Semantic (vector) search in ChromaDB, strictly scoped to one `candidate_id`.
    """
    collection = get_chroma_collection(persist_directory=persist_directory)
    existing = collection.get(where={"candidate_id": candidate_id}, include=[])
    available = len(existing.get("ids", []))
    if available == 0:
        return []

    query_vector = get_embeddings_client().embed_query(query)
    n_results = min(top_k, available)

    results = collection.query(
        query_embeddings=[query_vector],
        n_results=n_results,
        where={"candidate_id": candidate_id},
        include=["documents", "metadatas", "distances"],
    )

    ids = results["ids"][0]
    docs = results["documents"][0]
    metas = results["metadatas"][0]
    distances = results["distances"][0]

    chunks: List[RetrievedChunk] = []
    for chunk_id, text, meta, distance in zip(ids, docs, metas, distances):
        # Chroma cosine distance: 0.0 = identical, higher = less similar -> invert to similarity.
        similarity = round(1.0 - float(distance), 4)
        chunks.append(
            RetrievedChunk(
                chunk_id=chunk_id,
                text=text,
                metadata=meta or {},
                score=similarity,
                source="dense",
            )
        )

    logger.info(
        f"Dense search returned {len(chunks)} chunks",
        extra={"candidate_id": candidate_id, "top_k": top_k},
    )
    return chunks


def sparse_bm25_search(
    query: str,
    candidate_id: str,
    top_k: int = 10,
    persist_directory: Optional[str] = None,
) -> List[RetrievedChunk]:
    """
    Keyword (BM25) search over the candidate's raw chunks already stored in ChromaDB.
    No second database needed — single source of truth, zero extra RAM footprint.
    """
    collection = get_chroma_collection(persist_directory=persist_directory)
    stored = collection.get(
        where={"candidate_id": candidate_id},
        include=["documents", "metadatas"],
    )

    ids = stored.get("ids", [])
    docs = stored.get("documents", [])
    metas = stored.get("metadatas", [])
    if not ids:
        return []

    tokenized_corpus = [tokenize(text) for text in docs]
    bm25 = BM25Okapi(tokenized_corpus)

    query_tokens = tokenize(query)
    if not query_tokens:
        return []

    scores = bm25.get_scores(query_tokens)
    query_token_set = set(query_tokens)

    # Pair each score with its original index, sort highest-first.
    # For tiny corpora (e.g. 2-chunk resume), BM25 IDF can equal 0.0 when a term appears
    # in half the chunks — so we also keep chunks with an actual keyword overlap.
    ranked = sorted(enumerate(scores), key=lambda item: item[1], reverse=True)
    chunks: List[RetrievedChunk] = []

    for idx, score in ranked:
        has_token_match = bool(query_token_set.intersection(tokenized_corpus[idx]))
        if score <= 0 and not has_token_match:
            continue
        chunks.append(
            RetrievedChunk(
                chunk_id=ids[idx],
                text=docs[idx],
                metadata=metas[idx] or {},
                score=round(float(score), 4),
                source="sparse",
            )
        )
        if len(chunks) >= top_k:
            break

    logger.info(
        f"BM25 sparse search returned {len(chunks)} chunks",
        extra={"candidate_id": candidate_id, "top_k": top_k},
    )
    return chunks
