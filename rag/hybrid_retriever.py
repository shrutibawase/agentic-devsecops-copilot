"""
Hybrid SRE RAG Retriever with Reciprocal Rank Fusion (RRF)
Fuses BM25 keyword precision with dense semantic vector similarity for optimal incident resolution.
Author: Shruti Bawase
"""

import logging
from typing import List, Dict, Any
from rag.chunker import DocumentChunk
from rag.bm25 import BM25Retriever
from rag.vector_store import DenseVectorStore

logger = logging.getLogger("MCP-HybridRetriever")

class HybridRetriever:
    """
    Combines BM25 lexical retrieval and dense vector cosine similarity via Reciprocal Rank Fusion (RRF).
    RRF Score: sum(1 / (k + rank))
    """
    def __init__(self, rrf_k: int = 60):
        self.rrf_k = rrf_k
        self.bm25 = BM25Retriever()
        self.vector_store = DenseVectorStore()
        self.chunks: List[DocumentChunk] = []

    def index_documents(self, chunks: List[DocumentChunk]):
        """
        Populates both the sparse BM25 inverted index and the dense vector store.
        """
        self.chunks = chunks
        self.bm25.index(chunks)
        self.vector_store.add_documents(chunks)
        logger.info(f"Hybrid index constructed over {len(chunks)} chunks.")

    def search(
        self,
        query: str,
        top_k: int = 3,
        bm25_weight: float = 0.5,
        vector_weight: float = 0.5
    ) -> List[Dict[str, Any]]:
        """
        Executes parallel BM25 and vector queries, merging results with weighted RRF.
        """
        bm25_results = self.bm25.search(query, top_k=top_k * 2)
        vector_results = self.vector_store.similarity_search(query, top_k=top_k * 2)

        # Build reciprocal rank map: chunk_id -> rrf_score
        rrf_scores: Dict[str, float] = {}
        chunk_map: Dict[str, Dict[str, Any]] = {}

        # 1. Process BM25 ranks
        for rank, item in enumerate(bm25_results):
            cid = item["chunk_id"]
            chunk_map[cid] = item
            rrf_score = bm25_weight / (self.rrf_k + rank + 1)
            rrf_scores[cid] = rrf_scores.get(cid, 0.0) + rrf_score

        # 2. Process Vector ranks
        for rank, item in enumerate(vector_results):
            cid = item["chunk_id"]
            if cid not in chunk_map:
                chunk_map[cid] = item
            rrf_score = vector_weight / (self.rrf_k + rank + 1)
            rrf_scores[cid] = rrf_scores.get(cid, 0.0) + rrf_score

        # Sort by fused RRF score
        sorted_chunks = sorted(rrf_scores.items(), key=lambda x: x[1], reverse=True)

        final_results = []
        for cid, score in sorted_chunks[:top_k]:
            item = chunk_map[cid]
            final_results.append({
                "chunk_id": cid,
                "source_id": item["source_id"],
                "score": round(score, 6),
                "text": item["text"],
                "metadata": item["metadata"],
                "retrieval_method": "hybrid_rrf"
            })
        return final_results
