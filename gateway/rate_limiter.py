"""
Token Bucket Rate Limiter & Concurrency Throttling Guard
Enforces strict Tokens-Per-Minute (TPM) and Requests-Per-Minute (RPM) limits per client.
Author: Shruti Bawase
"""

import time
import threading
from typing import Dict, Any, Tuple, Optional

class TokenBucket:
    def __init__(self, capacity: float, refill_rate: float):
        self.capacity = capacity
        self.tokens = capacity
        self.refill_rate = refill_rate  # tokens added per second
        self.last_refill = time.time()
        self.lock = threading.Lock()

    def _refill(self):
        now = time.time()
        delta = now - self.last_refill
        self.tokens = min(self.capacity, self.tokens + delta * self.refill_rate)
        self.last_refill = now

    def consume(self, amount: float = 1.0) -> Tuple[bool, float]:
        """
        Attempts to consume tokens from the bucket.
        Returns: (success: bool, retry_after_seconds: float)
        """
        with self.lock:
            self._refill()
            if self.tokens >= amount:
                self.tokens -= amount
                return True, 0.0
            else:
                needed = amount - self.tokens
                retry_after = needed / self.refill_rate if self.refill_rate > 0 else 60.0
                return False, round(retry_after, 2)

class RateLimiter:
    """
    Multi-tenant rate limiting manager enforcing dual TPM (tokens) and RPM (requests) constraints.
    """
    def __init__(
        self,
        default_rpm: int = 60,
        default_tpm: int = 40000,
        burst_multiplier: float = 1.25
    ):
        self.default_rpm = default_rpm
        self.default_tpm = default_tpm
        self.burst_multiplier = burst_multiplier
        self.request_buckets: Dict[str, TokenBucket] = {}
        self.token_buckets: Dict[str, TokenBucket] = {}
        self._lock = threading.Lock()

    def _get_buckets(self, client_id: str) -> Tuple[TokenBucket, TokenBucket]:
        with self._lock:
            if client_id not in self.request_buckets:
                # RPM: requests per second
                rpm_cap = self.default_rpm * self.burst_multiplier
                rpm_rate = self.default_rpm / 60.0
                self.request_buckets[client_id] = TokenBucket(capacity=rpm_cap, refill_rate=rpm_rate)

                # TPM: tokens per second
                tpm_cap = self.default_tpm * self.burst_multiplier
                tpm_rate = self.default_tpm / 60.0
                self.token_buckets[client_id] = TokenBucket(capacity=tpm_cap, refill_rate=tpm_rate)

            return self.request_buckets[client_id], self.token_buckets[client_id]

    def acquire(self, client_id: str = "default", estimated_tokens: int = 100) -> Tuple[bool, float]:
        """
        Evaluates both request count and token volume.
        Returns: (allowed: bool, wait_time: float)
        """
        req_bucket, token_bucket = self._get_buckets(client_id)

        # 1. Check request rate limit (RPM)
        allowed_req, wait_req = req_bucket.consume(1.0)
        if not allowed_req:
            return False, wait_req

        # 2. Check token volume rate limit (TPM)
        allowed_token, wait_token = token_bucket.consume(float(estimated_tokens))
        if not allowed_token:
            return False, wait_token

        return True, 0.0

    def get_status(self, client_id: str = "default") -> Dict[str, Any]:
        req_bucket, token_bucket = self._get_buckets(client_id)
        with req_bucket.lock, token_bucket.lock:
            req_bucket._refill()
            token_bucket._refill()
            return {
                "client_id": client_id,
                "remaining_requests": int(req_bucket.tokens),
                "remaining_tokens": int(token_bucket.tokens),
                "capacity_rpm": int(req_bucket.capacity),
                "capacity_tpm": int(token_bucket.capacity)
            }
