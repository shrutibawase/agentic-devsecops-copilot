"""
Automated Security & Compliance Test Suite for LLMOps Gateway
Tests Secret Redaction, Token Bucket Rate Limiting, FinOps Cost Estimation, and Cryptographic Audit Ledger.
Author: Shruti Bawase
"""

import unittest
from gateway.scrubber import SecretScrubber
from gateway.rate_limiter import RateLimiter, TokenBucket
from gateway.cost_tracker import CostTracker
from gateway.audit_logger import AuditLedger
from gateway.llm_proxy import LLMGateway

class TestLLMOpsGateway(unittest.TestCase):
    def setUp(self):
        self.scrubber = SecretScrubber()

    def test_scrubber_redacts_private_keys(self):
        raw = "Error log with key:\n-----BEGIN RSA PRIVATE KEY-----\nMIIEowIBAAKCAQEA0\n-----END RSA PRIVATE KEY-----\nDone."
        sanitized, stats = self.scrubber.scrub(raw)
        self.assertNotIn("BEGIN RSA PRIVATE KEY", sanitized)
        self.assertIn("[REDACTED_PRIVATE_KEY]", sanitized)
        self.assertEqual(stats.get("PRIVATE_KEY"), 1)

    def test_scrubber_redacts_azure_conn_string(self):
        raw = "Failed backup with DefaultEndpointsProtocol=https;AccountName=prodstorage;AccountKey=AbCdEf1234567890==;EndpointSuffix=core.windows.net"
        sanitized, stats = self.scrubber.scrub(raw)
        self.assertNotIn("AccountKey=", sanitized)
        self.assertIn("[REDACTED_AZURE_STORAGE_CONN_STRING]", sanitized)

    def test_scrubber_redacts_github_tokens(self):
        raw = "git push with ghp_111122223333444455556666777788889999"
        sanitized, stats = self.scrubber.scrub(raw)
        self.assertNotIn("ghp_", sanitized)
        self.assertIn("[REDACTED_GITHUB_TOKEN]", sanitized)

    def test_scrubber_redacts_aws_access_keys(self):
        raw = "Terraform init failed with provider access key AKIAIOSFODNN7EXAMPLE"
        sanitized, stats = self.scrubber.scrub(raw)
        self.assertNotIn("AKIAIOSFODNN7EXAMPLE", sanitized)
        self.assertIn("[REDACTED_AWS_ACCESS_KEY]", sanitized)

    def test_scrubber_redacts_jwt_tokens(self):
        raw = "Authorization header: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dozG4B_example_sig"
        sanitized, stats = self.scrubber.scrub(raw)
        self.assertNotIn("eyJhbGci", sanitized)
        self.assertIn("[REDACTED_JWT_TOKEN]", sanitized)

    def test_scrubber_redacts_ip_addresses(self):
        raw = "Unauthorized SSH attempt from 198.51.100.42 targeting internal host 10.100.1.5"
        sanitized, stats = self.scrubber.scrub(raw)
        self.assertNotIn("198.51.100.42", sanitized)
        self.assertIn("[REDACTED_IP_ADDRESS]", sanitized)

    def test_rate_limiter_allows_under_quota(self):
        limiter = RateLimiter(default_rpm=100, default_tpm=10000)
        allowed, wait_sec = limiter.acquire("test-client", estimated_tokens=50)
        self.assertTrue(allowed)
        self.assertEqual(wait_sec, 0.0)

    def test_rate_limiter_throttles_burst(self):
        # 2 RPM capacity bucket
        bucket = TokenBucket(capacity=2.0, refill_rate=0.01)
        ok1, _ = bucket.consume(1.0)
        ok2, _ = bucket.consume(1.0)
        ok3, wait = bucket.consume(1.0)
        self.assertTrue(ok1)
        self.assertTrue(ok2)
        self.assertFalse(ok3)
        self.assertGreater(wait, 0.0)

    def test_cost_tracker_model_calculations(self):
        tracker = CostTracker(default_model="gpt-4o")
        # 10,000 input tokens ($0.025) + 5,000 output tokens ($0.05) = $0.075
        cost = tracker.calculate_cost(input_tokens=10_000, output_tokens=5_000, model="gpt-4o")
        self.assertEqual(cost, 0.075)

        claude_cost = tracker.calculate_cost(input_tokens=10_000, output_tokens=5_000, model="claude-3-5-sonnet")
        self.assertEqual(claude_cost, 0.105)

    def test_audit_ledger_hash_chain_integrity(self):
        ledger = AuditLedger()
        e1 = ledger.log("client-1", "Prompt text 1", 1, "gpt-4o", 100, 0.001, 15.2)
        e2 = ledger.log("client-1", "Prompt text 2", 0, "gpt-4o", 150, 0.0015, 18.4)
        
        # Verify valid chain
        self.assertTrue(ledger.verify_integrity())
        self.assertEqual(e2.prev_hash, e1.curr_hash)

        # Introduce tamper
        e1.model = "hacked-model"
        self.assertFalse(ledger.verify_integrity())

    def test_llm_gateway_end_to_end_pipeline(self):
        gw = LLMGateway()
        res = gw.execute_query("CRITICAL alert from 192.168.1.50 with api_key: secretpassword123")
        self.assertIn("[REDACTED_IP_ADDRESS]", res["sanitized_prompt"])
        self.assertIn("[REDACTED_SECRET]", res["sanitized_prompt"])
        self.assertFalse(res["cached_hit"])
        self.assertIn("audit_hash", res)
        self.assertTrue(len(res["audit_hash"]) == 64)

        # Test cache hit on repeat
        res_cached = gw.execute_query("CRITICAL alert from 192.168.1.50 with api_key: secretpassword123")
        self.assertTrue(res_cached["cached_hit"])
        self.assertEqual(res_cached["cost_usd"], 0.0)

if __name__ == "__main__":
    unittest.main()
