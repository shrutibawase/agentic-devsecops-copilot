"""
Enterprise SRE RAG (Retrieval-Augmented Generation) Indexer & Semantic Retriever
Powered by Knowledge Ingestion Pipeline and Hybrid Reciprocal Rank Fusion (RRF).
Author: Shruti Bawase
"""

import os
import logging
from typing import List, Dict, Any, Optional
from rag.chunker import DocumentChunk
from rag.hybrid_retriever import HybridRetriever
from rag.ingest import KnowledgeIngestionPipeline

logger = logging.getLogger("MCP-SRERetriever")

class SRERetriever:
    """
    Production-grade enterprise SRE knowledge retriever.
    Ingests runbooks, indexes into hybrid BM25 + dense vector space, and resolves incident queries.
    """
    def __init__(self, knowledge_dir: Optional[str] = None):
        self.pipeline = KnowledgeIngestionPipeline(knowledge_dir=knowledge_dir)
        self.hybrid = HybridRetriever()
        self._initialize_index()

    def _initialize_index(self):
        chunks = self.pipeline.load_and_chunk_all()
        if chunks:
            self.hybrid.index_documents(chunks)
        else:
            # Fallback to in-memory core chunks if directory is empty
            fallback_chunks = [
                DocumentChunk(
                    text="When a pod exits with status code 137, the Linux kernel OOM killer terminated the process. Increase resource limits in Helm values.yaml by 50% and apply HPA autoscale.",
                    metadata={"chunk_id": "RB-001-fallback", "source_id": "RB-001-oomkilled", "title": "Pod OOMKilled Remediation"}
                ),
                DocumentChunk(
                    text="When manual changes occur in Azure portal causing state drift: compare live resource attributes and execute terraform apply to reconcile drift.",
                    metadata={"chunk_id": "RB-002-fallback", "source_id": "RB-002-state-drift", "title": "Terraform State Drift Remediation"}
                )
            ]
            self.hybrid.index_documents(fallback_chunks)

    def search(self, query: str, top_k: int = 2) -> List[Dict[str, Any]]:
        """
        Executes hybrid search across indexed runbooks and ADRs.
        """
        results = self.hybrid.search(query, top_k=top_k)
        
        # Format outputs cleanly for SRE Copilot consumption
        formatted = []
        for r in results:
            meta = r.get("metadata", {})
            source_id = r.get("source_id", "Unknown")
            title = meta.get("title") or source_id.replace("-", " ").title()
            formatted.append({
                "score": r["score"],
                "id": source_id,
                "title": title,
                "chunk_id": r["chunk_id"],
                "content": r["text"]
            })
        return formatted
