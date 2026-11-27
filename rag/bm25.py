"""
Okapi BM25 Lexical Ranking Engine for SRE Technical Incident Retrieval
Provides fast, exact keyword retrieval for error codes, pod statuses, and KQL queries.
Author: Shruti Bawase
"""

import math
import re
from typing import List, Dict, Any, Tuple
from rag.chunker import DocumentChunk

def tokenize(text: str) -> List[str]:
    """
    Tokenizes text into alphanumeric tokens, preserving technical tags and hyphenated words.
    """
    clean_text = text.lower()
    return re.findall(r"[a-zA-Z0-9_\-\.:]+", clean_text)

class BM25Retriever:
    """
    Okapi BM25 scoring algorithm:
    Score(D, Q) = sum( IDF(qi) * (f(qi, D) * (k1 + 1)) / (f(qi, D) + k1 * (1 - b + b * (|D| / avgdl))) )
    """
    def __init__(self, k1: float = 1.5, b: float = 0.75):
        self.k1 = k1
        self.b = b
        self.chunks: List[DocumentChunk] = []
        self.doc_len: List[int] = []
        self.avg_doc_len: float = 0.0
        self.doc_freq: Dict[str, int] = {}
        self.idf: Dict[str, float] = {}
        self.total_docs: int = 0

    def index(self, chunks: List[DocumentChunk]):
        """
        Builds the inverted index and precomputes IDF tables.
        """
        self.chunks = chunks
        self.total_docs = len(chunks)
        self.doc_len = []
        self.doc_freq = {}
        total_length = 0

        for chunk in chunks:
            tokens = tokenize(chunk.text)
            self.doc_len.append(len(tokens))
            total_length += len(tokens)
            
            seen_tokens = set(tokens)
            for token in seen_tokens:
                self.doc_freq[token] = self.doc_freq.get(token, 0) + 1

        self.avg_doc_len = (total_length / self.total_docs) if self.total_docs > 0 else 0.0
        
        # Precompute IDF with Robertson-Spärck Jones smoothing
        for term, freq in self.doc_freq.items():
            self.idf[term] = math.log(1.0 + (self.total_docs - freq + 0.5) / (freq + 0.5))

    def score(self, query: str) -> List[Tuple[int, float]]:
        """
        Scores all indexed documents against the input query.
        Returns list of (chunk_index, score).
        """
        query_tokens = tokenize(query)
        scores = []

        for idx, chunk in enumerate(self.chunks):
            doc_tokens = tokenize(chunk.text)
            doc_length = self.doc_len[idx]
            
            # Count term frequencies in this document
            tf: Dict[str, int] = {}
            for t in doc_tokens:
                tf[t] = tf.get(t, 0) + 1

            chunk_score = 0.0
            for q_term in query_tokens:
                if q_term not in tf:
                    continue
                term_idf = self.idf.get(q_term, 0.0)
                term_tf = tf[q_term]
                
                # BM25 term weighting formula
                numerator = term_tf * (self.k1 + 1.0)
                denominator = term_tf + self.k1 * (1.0 - self.b + self.b * (doc_length / (self.avg_doc_len or 1.0)))
                chunk_score += term_idf * (numerator / denominator)

            scores.append((idx, chunk_score))

        scores.sort(key=lambda x: x[1], reverse=True)
        return scores

    def search(self, query: str, top_k: int = 3) -> List[Dict[str, Any]]:
        """
        Returns top-k matching document chunks formatted with scores and metadata.
        """
        ranked = self.score(query)
        results = []
        for idx, score_val in ranked[:top_k]:
            if score_val <= 0.0:
                continue
            chunk = self.chunks[idx]
            results.append({
                "chunk_id": chunk.metadata.get("chunk_id"),
                "source_id": chunk.metadata.get("source_id"),
                "score": round(score_val, 4),
                "text": chunk.text,
                "metadata": chunk.metadata
            })
        return results
