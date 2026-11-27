"""
Automated SRE Runbook & Knowledge Ingestion Pipeline
Loads markdown documents, extracts structured frontmatter, and chunks documents for vector indexing.
Author: Shruti Bawase
"""

import os
import sys
import glob
import logging

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from typing import List, Dict, Any, Optional
from rag.chunker import RecursiveCharacterChunker, DocumentChunk

logger = logging.getLogger("MCP-RAGIngest")

DEFAULT_KNOWLEDGE_DIR = os.path.join(os.path.dirname(__file__), "knowledge")

class KnowledgeIngestionPipeline:
    def __init__(self, knowledge_dir: Optional[str] = None, chunk_size: int = 400, chunk_overlap: int = 80):
        self.knowledge_dir = knowledge_dir or DEFAULT_KNOWLEDGE_DIR
        self.chunker = RecursiveCharacterChunker(chunk_size=chunk_size, chunk_overlap=chunk_overlap)

    def load_and_chunk_all(self) -> List[DocumentChunk]:
        """
        Discovers all .md files in the knowledge directory and chunks them.
        """
        pattern = os.path.join(self.knowledge_dir, "*.md")
        files = glob.glob(pattern)
        all_chunks: List[DocumentChunk] = []

        if not files:
            logger.warning(f"No knowledge markdown files found in {self.knowledge_dir}")
            return all_chunks

        for file_path in files:
            source_id = os.path.splitext(os.path.basename(file_path))[0]
            try:
                with open(file_path, "r", encoding="utf-8") as f:
                    content = f.read()
                
                doc_chunks = self.chunker.split_text(content, source_id=source_id)
                all_chunks.extend(doc_chunks)
                logger.info(f"Loaded '{source_id}': generated {len(doc_chunks)} chunks.")
            except Exception as e:
                logger.error(f"Failed to ingest file '{file_path}': {e}")

        logger.info(f"Ingestion complete. Total chunks across knowledge base: {len(all_chunks)}.")
        return all_chunks

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    pipeline = KnowledgeIngestionPipeline()
    chunks = pipeline.load_and_chunk_all()
    print(f"Successfully processed {len(chunks)} chunks.")
    if chunks:
        print(f"Sample chunk: {chunks[0]}")
