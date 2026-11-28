"""
Cryptographic Tamper-Evident Audit Ledger for LLMOps Gateway
Implements SHA-256 hash chaining for immutable audit trails meeting SOC 2 and ISO 27001 standards.
Author: Shruti Bawase
"""

import time
import json
import hashlib
from typing import Dict, Any, List, Optional

GENESIS_HASH = "0" * 64

class AuditEntry:
    def __init__(
        self,
        index: int,
        timestamp: float,
        caller_id: str,
        sanitized_prompt_hash: str,
        redaction_count: int,
        model: str,
        tokens_consumed: int,
        cost_usd: float,
        latency_ms: float,
        prev_hash: str
    ):
        self.index = index
        self.timestamp = timestamp
        self.caller_id = caller_id
        self.sanitized_prompt_hash = sanitized_prompt_hash
        self.redaction_count = redaction_count
        self.model = model
        self.tokens_consumed = tokens_consumed
        self.cost_usd = cost_usd
        self.latency_ms = latency_ms
        self.prev_hash = prev_hash
        self.curr_hash = self._compute_hash()

    def _compute_hash(self) -> str:
        payload = f"{self.index}:{self.timestamp}:{self.caller_id}:{self.sanitized_prompt_hash}:{self.redaction_count}:{self.model}:{self.tokens_consumed}:{self.cost_usd}:{self.latency_ms}:{self.prev_hash}"
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "index": self.index,
            "timestamp": self.timestamp,
            "caller_id": self.caller_id,
            "prompt_hash": self.sanitized_prompt_hash,
            "redactions": self.redaction_count,
            "model": self.model,
            "tokens": self.tokens_consumed,
            "cost_usd": self.cost_usd,
            "latency_ms": self.latency_ms,
            "prev_hash": self.prev_hash,
            "hash": self.curr_hash
        }

class AuditLedger:
    """
    Append-only cryptographic audit chain.
    """
    def __init__(self):
        self.entries: List[AuditEntry] = []

    def log(
        self,
        caller_id: str,
        sanitized_prompt: str,
        redaction_count: int,
        model: str,
        tokens_consumed: int,
        cost_usd: float,
        latency_ms: float
    ) -> AuditEntry:
        prev_hash = self.entries[-1].curr_hash if self.entries else GENESIS_HASH
        prompt_hash = hashlib.sha256(sanitized_prompt.encode("utf-8")).hexdigest()
        
        entry = AuditEntry(
            index=len(self.entries),
            timestamp=time.time(),
            caller_id=caller_id,
            sanitized_prompt_hash=prompt_hash,
            redaction_count=redaction_count,
            model=model,
            tokens_consumed=tokens_consumed,
            cost_usd=cost_usd,
            latency_ms=round(latency_ms, 2),
            prev_hash=prev_hash
        )
        self.entries.append(entry)
        return entry

    def verify_integrity(self) -> bool:
        """
        Validates the complete hash chain from Genesis to current head.
        Returns False if any tampering occurred.
        """
        for i, entry in enumerate(self.entries):
            # Check expected prev_hash
            expected_prev = GENESIS_HASH if i == 0 else self.entries[i - 1].curr_hash
            if entry.prev_hash != expected_prev:
                return False
            # Recalculate and verify current hash
            if entry.curr_hash != entry._compute_hash():
                return False
        return True

    def export_json(self) -> str:
        return json.dumps([e.to_dict() for e in self.entries], indent=2)
