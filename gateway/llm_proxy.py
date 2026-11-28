"""
Enterprise LLMOps Gateway Controller
Orchestrates Zero-Trust Secret Scrubbing, Rate Limiting, FinOps Cost Tracking, and Cryptographic Auditing.
Author: Shruti Bawase
"""

import time
import hashlib
from typing import Dict, Any, Tuple, Optional
from gateway.scrubber import SecretScrubber
from gateway.rate_limiter import RateLimiter
from gateway.cost_tracker import CostTracker
from gateway.audit_logger import AuditLedger

class LLMGateway:
    """
    Unified LLMOps security gateway proxy.
    """
    def __init__(
        self,
        default_rpm: int = 60,
        default_tpm: int = 40000,
        budget_threshold_usd: float = 50.0,
        default_model: str = "gpt-4o"
    ):
        self.scrubber = SecretScrubber()
        self.rate_limiter = RateLimiter(default_rpm=default_rpm, default_tpm=default_tpm)
        self.cost_tracker = CostTracker(default_model=default_model, budget_threshold_usd=budget_threshold_usd)
        self.audit_ledger = AuditLedger()
        self.cache: Dict[str, Dict[str, Any]] = {}

    def sanitize_prompt(self, text: str) -> str:
        """
        Backwards-compatible prompt sanitizer returning redacted text.
        """
        sanitized, _ = self.scrubber.scrub(text)
        return sanitized

    def execute_query(
        self,
        prompt: str,
        client_id: str = "default",
        model: str = "gpt-4o"
    ) -> Dict[str, Any]:
        """
        Executes complete secure LLMOps lifecycle:
        1. Rate Limit Enforcement
        2. Zero-Trust PII / Secret Scrubbing
        3. Response Cache Lookup
        4. Model Inference Simulation
        5. FinOps Cost Accounting
        6. Cryptographic Tamper-Evident Ledger Audit
        """
        start_time = time.time()

        # Step 1: Zero-Trust Secret Scrubbing
        sanitized_prompt, redaction_stats = self.scrubber.scrub(prompt)
        input_tokens = max(1, len(sanitized_prompt.split()))

        # Step 2: Rate Limit Throttling
        allowed, wait_seconds = self.rate_limiter.acquire(client_id, estimated_tokens=input_tokens)
        if not allowed:
            raise PermissionError(f"HTTP 429 Too Many Requests: Rate limit exceeded for client '{client_id}'. Retry after {wait_seconds}s.")

        # Step 3: Cache Verification
        prompt_hash = hashlib.sha256(sanitized_prompt.encode("utf-8")).hexdigest()
        if prompt_hash in self.cache:
            cached_data = self.cache[prompt_hash]
            cost_rec = self.cost_tracker.record_usage(input_tokens, 0, model=model, cached_hit=True)
            latency = (time.time() - start_time) * 1000.0
            
            audit_entry = self.audit_ledger.log(
                caller_id=client_id,
                sanitized_prompt=sanitized_prompt,
                redaction_count=sum(redaction_stats.values()),
                model=model,
                tokens_consumed=0,
                cost_usd=0.0,
                latency_ms=latency
            )

            return {
                "response": cached_data["response"],
                "cached_hit": True,
                "sanitized_prompt": sanitized_prompt,
                "redactions": redaction_stats,
                "input_tokens": input_tokens,
                "output_tokens": 0,
                "cost_usd": 0.0,
                "latency_ms": round(latency, 2),
                "audit_hash": audit_entry.curr_hash
            }

        # Step 4: Simulate LLM Model Inference Output
        output_tokens = input_tokens * 2
        response_text = f"[Autonomous SRE Copilot Response] Telemetry analysis verified for: {sanitized_prompt[:60]}... Zero secrets leaked."
        
        # Step 5: FinOps Cost Recording
        cost_rec = self.cost_tracker.record_usage(input_tokens, output_tokens, model=model, cached_hit=False)
        latency = (time.time() - start_time) * 1000.0

        # Step 6: Immutable Cryptographic Audit Log
        audit_entry = self.audit_ledger.log(
            caller_id=client_id,
            sanitized_prompt=sanitized_prompt,
            redaction_count=sum(redaction_stats.values()),
            model=model,
            tokens_consumed=input_tokens + output_tokens,
            cost_usd=cost_rec["cost_usd"],
            latency_ms=latency
        )

        result = {
            "response": response_text,
            "cached_hit": False,
            "sanitized_prompt": sanitized_prompt,
            "redactions": redaction_stats,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "cost_usd": cost_rec["cost_usd"],
            "latency_ms": round(latency, 2),
            "audit_hash": audit_entry.curr_hash
        }
        self.cache[prompt_hash] = result
        return result
