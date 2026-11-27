"""
Automated Unit & Retrieval Benchmark Test Suite for SRE RAG Engine
Tests Document Chunking, BM25 Lexical Ranking, Dense Vector Store, and Hybrid RRF.
Author: Shruti Bawase
"""

import os
import tempfile
import unittest
from rag.chunker import RecursiveCharacterChunker, DocumentChunk
from rag.bm25 import BM25Retriever
from rag.vector_store import DenseVectorStore
from rag.hybrid_retriever import HybridRetriever
from rag.ingest import KnowledgeIngestionPipeline
from rag.retriever import SRERetriever

class TestRAGEngine(unittest.TestCase):
    def test_recursive_chunker_respects_size(self):
        text = "Paragraph one with several words.\n\nParagraph two with more technical context.\n\nParagraph three."
        chunker = RecursiveCharacterChunker(chunk_size=50, chunk_overlap=10)
        chunks = chunker.split_text(text, source_id="test_doc")
        self.assertGreater(len(chunks), 1)
        for c in chunks:
            self.assertIn("chunk_id", c.metadata)
            self.assertEqual(c.metadata["source_id"], "test_doc")

    def test_bm25_exact_keyword_retrieval(self):
        chunks = [
            DocumentChunk("Kubernetes pod crashed with OOMKilled exit code 137.", {"chunk_id": "c1", "source_id": "s1"}),
            DocumentChunk("Terraform state drift detected in security rule.", {"chunk_id": "c2", "source_id": "s2"}),
            DocumentChunk("Azure Firewall TLS inspection certificate expired.", {"chunk_id": "c3", "source_id": "s3"})
        ]
        bm25 = BM25Retriever()
        bm25.index(chunks)
        results = bm25.search("OOMKilled 137", top_k=1)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["chunk_id"], "c1")
        self.assertGreater(results[0]["score"], 0.0)

    def test_vector_store_cosine_similarity(self):
        chunks = [
            DocumentChunk("Memory exhaustion leads to process termination by kernel.", {"chunk_id": "c1", "source_id": "s1"}),
            DocumentChunk("Network firewall dropped incoming unauthorized traffic packet.", {"chunk_id": "c2", "source_id": "s2"})
        ]
        vs = DenseVectorStore(dimension=128)
        vs.add_documents(chunks)
        results = vs.similarity_search("memory termination", top_k=1)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["chunk_id"], "c1")

    def test_vector_store_persistence(self):
        chunks = [
            DocumentChunk("Sample text to persist in vector store.", {"chunk_id": "c1", "source_id": "s1"})
        ]
        vs = DenseVectorStore(dimension=64)
        vs.add_documents(chunks)

        with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as tmp:
            tmp_path = tmp.name

        try:
            vs.save_to_disk(tmp_path)
            loaded_vs = DenseVectorStore()
            loaded_vs.load_from_disk(tmp_path)
            self.assertEqual(len(loaded_vs.chunks), 1)
            self.assertEqual(loaded_vs.chunks[0].text, chunks[0].text)
        finally:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)

    def test_hybrid_retriever_rrf_scoring(self):
        chunks = [
            DocumentChunk("Pod memory limit exceeded with SIGKILL 137.", {"chunk_id": "c1", "source_id": "s1"}),
            DocumentChunk("Database connection timeout during peak transactions.", {"chunk_id": "c2", "source_id": "s2"}),
            DocumentChunk("Terraform network security group drift detected.", {"chunk_id": "c3", "source_id": "s3"})
        ]
        hybrid = HybridRetriever(rrf_k=60)
        hybrid.index_documents(chunks)
        results = hybrid.search("SIGKILL pod memory", top_k=1)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["chunk_id"], "c1")
        self.assertEqual(results[0]["retrieval_method"], "hybrid_rrf")

    def test_knowledge_ingestion_pipeline(self):
        pipeline = KnowledgeIngestionPipeline()
        chunks = pipeline.load_and_chunk_all()
        self.assertGreater(len(chunks), 10)
        source_ids = {c.metadata["source_id"] for c in chunks}
        self.assertIn("RB-001-oomkilled", source_ids)
        self.assertIn("RB-002-state-drift", source_ids)

    def test_sre_retriever_end_to_end(self):
        retriever = SRERetriever()
        results = retriever.search("CrashLoopBackOff readiness probe failure", top_k=1)
        self.assertGreater(len(results), 0)
        self.assertIn("crashloop", results[0]["id"].lower())

if __name__ == "__main__":
    unittest.main()
