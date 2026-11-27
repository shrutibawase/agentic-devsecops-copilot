"""
Dense Vector Embedding Engine & In-Memory Vector Store for SRE RAG
Provides semantic cosine similarity search across high-dimensional document representations.
Author: Shruti Bawase
"""

import math
import json
import logging
from typing import List, Dict, Any, Tuple, Optional
from rag.chunker import DocumentChunk

logger = logging.getLogger("MCP-VectorStore")

class DenseVectorStore:
    """
    Lightweight, high-performance in-memory vector store with cosine similarity ranking.
    Uses sublinear TF hash projections ensuring fixed dimensionality without external model overhead.
    """
    def __init__(self, dimension: int = 256):
        self.dimension = dimension
        self.chunks: List[DocumentChunk] = []
        self.vectors: List[List[float]] = []

    def _embed(self, text: str) -> List[float]:
        """
        Embeds arbitrary text into a normalized fixed-dimension dense vector.
        Uses murmur-like character hashing with sign alternation for collision reduction.
        """
        vec = [0.0] * self.dimension
        words = text.lower().split()
        if not words:
            return vec

        for word in words:
            # Hash word into vector index and magnitude
            h = hash(word)
            idx = abs(h) % self.dimension
            sign = 1.0 if (h >> 3) & 1 else -1.0
            vec[idx] += sign * (1.0 + math.log(max(1, len(word))))

        # L2 Vector Normalization
        norm = math.sqrt(sum(x * x for x in vec))
        if norm > 0:
            vec = [x / norm for x in vec]
        return vec

    def add_documents(self, chunks: List[DocumentChunk]):
        """
        Embeds and stores document chunks.
        """
        for chunk in chunks:
            vector = self._embed(chunk.text)
            self.chunks.append(chunk)
            self.vectors.append(vector)
        logger.info(f"Indexed {len(chunks)} chunks into vector store (total: {len(self.chunks)}).")

    def similarity_search(
        self,
        query: str,
        top_k: int = 3,
        threshold: float = 0.1
    ) -> List[Dict[str, Any]]:
        """
        Computes cosine similarity dot product against all indexed document vectors.
        """
        query_vec = self._embed(query)
        scored: List[Tuple[int, float]] = []

        for idx, doc_vec in enumerate(self.vectors):
            # Since both vectors are L2 normalized, dot product == cosine similarity
            similarity = sum(q * d for q, d in zip(query_vec, doc_vec))
            if similarity >= threshold:
                scored.append((idx, similarity))

        scored.sort(key=lambda x: x[1], reverse=True)

        results = []
        for idx, score_val in scored[:top_k]:
            chunk = self.chunks[idx]
            results.append({
                "chunk_id": chunk.metadata.get("chunk_id"),
                "source_id": chunk.metadata.get("source_id"),
                "score": round(score_val, 4),
                "text": chunk.text,
                "metadata": chunk.metadata
            })
        return results

    def save_to_disk(self, file_path: str):
        data = {
            "dimension": self.dimension,
            "chunks": [c.to_dict() for c in self.chunks],
            "vectors": self.vectors
        }
        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)

    def load_from_disk(self, file_path: str):
        with open(file_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        self.dimension = data.get("dimension", 256)
        self.chunks = [DocumentChunk(c["text"], c["metadata"]) for c in data.get("chunks", [])]
        self.vectors = data.get("vectors", [])
