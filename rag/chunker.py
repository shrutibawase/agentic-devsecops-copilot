"""
Document Chunking & Text Splitter Engine for SRE RAG Knowledge Base
Supports recursive character chunking and markdown header splitting with overlap preservation.
Author: Shruti Bawase
"""

import re
from typing import List, Dict, Any, Optional

class DocumentChunk:
    def __init__(self, text: str, metadata: Dict[str, Any]):
        self.text = text
        self.metadata = metadata

    def to_dict(self) -> Dict[str, Any]:
        return {
            "text": self.text,
            "metadata": self.metadata
        }

    def __repr__(self):
        return f"<DocumentChunk id={self.metadata.get('chunk_id')} len={len(self.text)}>"

class RecursiveCharacterChunker:
    """
    Splits technical documents hierarchically across paragraphs, lines, and sentences
    maintaining a sliding overlap window to avoid context boundary truncation.
    """
    def __init__(
        self,
        chunk_size: int = 500,
        chunk_overlap: int = 100,
        separators: Optional[List[str]] = None
    ):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.separators = separators or ["\n## ", "\n### ", "\n\n", "\n", ". ", " "]

    def split_text(self, text: str, source_id: str = "doc") -> List[DocumentChunk]:
        raw_chunks = self._recursive_split(text, self.separators)
        merged_chunks = self._merge_splits(raw_chunks)
        
        chunks = []
        for idx, chunk_text in enumerate(merged_chunks):
            metadata = {
                "chunk_id": f"{source_id}-chunk-{idx + 1:03d}",
                "source_id": source_id,
                "index": idx,
                "char_length": len(chunk_text),
                "estimated_tokens": max(1, len(chunk_text.split()))
            }
            chunks.append(DocumentChunk(text=chunk_text, metadata=metadata))
        return chunks

    def _recursive_split(self, text: str, separators: List[str]) -> List[str]:
        final_splits = []
        separator = separators[-1]
        new_separators = []

        for i, sep in enumerate(separators):
            if sep in text:
                separator = sep
                new_separators = separators[i + 1:]
                break

        splits = text.split(separator)
        for s in splits:
            s_clean = s.strip()
            if not s_clean:
                continue
            if len(s_clean) <= self.chunk_size or not new_separators:
                final_splits.append(s_clean)
            else:
                final_splits.extend(self._recursive_split(s_clean, new_separators))
        return final_splits

    def _merge_splits(self, splits: List[str]) -> List[str]:
        merged = []
        current = ""

        for s in splits:
            if not current:
                current = s
            elif len(current) + len(s) + 1 <= self.chunk_size:
                current += "\n" + s
            else:
                merged.append(current)
                # Apply sliding overlap window from end of current chunk
                overlap_text = current[-self.chunk_overlap:] if len(current) > self.chunk_overlap else current
                current = overlap_text + "\n" + s if overlap_text else s

        if current:
            merged.append(current)
        return merged
