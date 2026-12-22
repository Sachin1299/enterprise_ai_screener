from typing import Dict, List, Optional

from app.core.logger import get_logger
from app.services.rag.retrievers import RetrievedChunk, dense_search, sparse_bm25_search

logger = get_logger("app.services.rag.hybrid")


def reciprocal_rank_fusion(
    ranked_lists: List[List[RetrievedChunk]],
    k: int = 60,
    top_k: int = 10,
) -> List[RetrievedChunk]:
    """
    Merges multiple ranked retrieval lists using Reciprocal Rank Fusion (RRF):
        RRF_score(doc) = sum(1 / (k + rank_i(doc)))

    Pure Python, scale-invariant (ignores incompatible raw cosine vs BM25 scores),
    and deduplicates chunks found by both retrievers.
    """
    rrf_scores: Dict[str, float] = {}
    chunks_by_id: Dict[str, RetrievedChunk] = {}

    for result_list in ranked_lists:
        for rank, chunk in enumerate(result_list, start=1):
            rrf_scores[chunk.chunk_id] = rrf_scores.get(chunk.chunk_id, 0.0) + (1.0 / (k + rank))
            if chunk.chunk_id not in chunks_by_id:
                chunks_by_id[chunk.chunk_id] = chunk

    sorted_ids = sorted(rrf_scores.keys(), key=lambda cid: rrf_scores[cid], reverse=True)

    fused: List[RetrievedChunk] = []
    for chunk_id in sorted_ids[:top_k]:
        original = chunks_by_id[chunk_id]
        fused.append(
            RetrievedChunk(
                chunk_id=original.chunk_id,
                text=original.text,
                metadata=original.metadata,
                score=round(rrf_scores[chunk_id], 6),
                source="rrf",
            )
        )

    return fused


def hybrid_search(
    query: str,
    candidate_id: str,
    top_k: int = 10,
    per_retriever_k: int = 10,
    rrf_k: int = 60,
    persist_directory: Optional[str] = None,
) -> List[RetrievedChunk]:
    """
    Runs both Dense (ChromaDB vector) and Sparse (BM25 keyword) search for one candidate,
    then fuses their rankings into a single deduplicated list via RRF.
    """
    dense_results = dense_search(
        query=query,
        candidate_id=candidate_id,
        top_k=per_retriever_k,
        persist_directory=persist_directory,
    )
    sparse_results = sparse_bm25_search(
        query=query,
        candidate_id=candidate_id,
        top_k=per_retriever_k,
        persist_directory=persist_directory,
    )

    fused = reciprocal_rank_fusion(
        ranked_lists=[dense_results, sparse_results],
        k=rrf_k,
        top_k=top_k,
    )

    logger.info(
        f"Hybrid search fused {len(fused)} chunks",
        extra={
            "candidate_id": candidate_id,
            "dense_count": len(dense_results),
            "sparse_count": len(sparse_results),
            "fused_count": len(fused),
        },
    )
    return fused

