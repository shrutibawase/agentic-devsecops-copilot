# Zero-Trust LLMOps Security Gateway Guide

This guide establishes the architectural security principles, multi-tier credential redaction rules, token bucket rate limiting mathematics, FinOps cost controls, and cryptographic audit chains governing the **Agentic DevSecOps LLMOps Gateway**.

---

## 1. Gateway Architectural Perimeter

In an enterprise environment, allowing raw SRE alerts or log traces into public LLM APIs violates compliance mandates (SOC 2, ISO/IEC 27001, PCI-DSS) and risks catastrophic credential exfiltration.

The **LLMOps Gateway** acts as a zero-trust intermediary proxy, applying rigorous shift-left security inspection to every prompt:

```
+-------------------------------------------------------------------------------+
|                       Incoming Production Telemetry / Alert                   |
+-------------------------------------------------------------------------------+
                                        │
                                        ▼
+-------------------------------------------------------------------------------+
|                     Step 1: Multi-Pattern Secret Scrubber                     |
|  - Redacts Private Keys, Azure Conn Strings, GitHub PATs, AWS Keys, JWTs, IPs  |
+-------------------------------------------------------------------------------+
                                        │
                                        ▼
+-------------------------------------------------------------------------------+
|                     Step 2: Token Bucket Rate Limiter                         |
|  - Dual-Constraint Enforcer: Requests/Min (RPM) & Tokens/Min (TPM)            |
+-------------------------------------------------------------------------------+
                                        │
                                        ▼
+-------------------------------------------------------------------------------+
|                     Step 3: Response Cache & FinOps Tracker                   |
|  - Prevents redundant inference costs & records per-token dollar spend        |
+-------------------------------------------------------------------------------+
                                        │
                                        ▼
+-------------------------------------------------------------------------------+
|                     Step 4: Tamper-Evident Cryptographic Ledger               |
|  - SHA-256 Hash Chained Audit Log (Genesis -> Previous -> Current Hash)      |
+-------------------------------------------------------------------------------+
```

---

## 2. Multi-Tier Credential Redaction Catalog

The `SecretScrubber` applies pre-compiled, high-confidence regular expressions to scrub sensitive enterprise identifiers before network egress:

| Secret Category | Target Pattern Signature | Redacted Replacement Token |
|:---|:---|:---|
| **Private Keys** | `-----BEGIN (?:RSA\|OPENSSH)? PRIVATE KEY-----` | `[REDACTED_PRIVATE_KEY]` |
| **Azure Storage** | `DefaultEndpointsProtocol=https;AccountName=...;AccountKey=...` | `[REDACTED_AZURE_STORAGE_CONN_STRING]` |
| **Azure SAS Tokens** | `(?i)sig=[a-zA-Z0-9%_\-\.]{20,}&se=...` | `[REDACTED_AZURE_SAS_TOKEN]` |
| **GitHub Tokens** | `(?:ghp\|gho\|ghu\|ghs\|ghr)_[a-zA-Z0-9]{36,255}` | `[REDACTED_GITHUB_TOKEN]` |
| **AWS Access Keys** | `\b(AKIA\|ABIA\|ACCA\|ASIA)[0-9A-Z]{16}\b` | `[REDACTED_AWS_ACCESS_KEY]` |
| **AWS Secret Keys** | `(?i)aws_secret_access_key\s*[:=]\s*...` | `aws_secret_access_key: [REDACTED_AWS_SECRET_KEY]` |
| **JWT Tokens** | `\bey[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b` | `[REDACTED_JWT_TOKEN]` |
| **Generic Secrets** | `(?i)(password\|secret\|api_key\|token)\s*[:=]\s*...` | `\1: [REDACTED_SECRET]` |
| **IPv4 Addresses** | `\b(?!127\.0\.0\.1)(?:[0-9]{1,3}\.){3}[0-9]{1,3}\b` | `[REDACTED_IP_ADDRESS]` |

---

## 3. Token Bucket Rate Limiting Mathematics

The gateway enforces rate limiting using the **Leaky / Token Bucket Algorithm** to eliminate runaway inference loops:
- **Replenishment Rate**: $\rho = \frac{\text{Quota}}{60} \text{ tokens/sec}$
- **Bucket Capacity**: $C = \text{Quota} \times \text{Burst Multiplier}$ ($1.25\times$)
- **Refill Logic**:
  $$\text{Tokens}_{\text{new}} = \min(C, \text{Tokens}_{\text{current}} + \Delta t \times \rho)$$
- If $\text{Tokens}_{\text{new}} < \text{Tokens}_{\text{requested}}$, the gateway raises HTTP 429 with calculated backoff:
  $$\text{Retry-After} = \frac{\text{Tokens}_{\text{requested}} - \text{Tokens}_{\text{new}}}{\rho}$$

---

## 4. FinOps Multi-Model Cost Accounting

The `CostTracker` computes per-call expenditure in real-time based on public frontier model pricing:

| Model Identifier | Input Rate ($ / 1M Tokens) | Output Rate ($ / 1M Tokens) | Cached Input ($ / 1M Tokens) |
|:---|:---:|:---:|:---:|
| **`gpt-4o`** | \$2.50 | \$10.00 | \$1.25 |
| **`claude-3-5-sonnet`** | \$3.00 | \$15.00 | \$1.50 |
| **`gemini-1-5-pro`** | \$1.25 | \$5.00 | \$0.625 |
| **`llama-3-70b`** | \$0.59 | \$0.79 | \$0.30 |

---

## 5. Cryptographic Tamper-Evident Audit Ledger

To meet SOC 2 Type II audit standards, every request is written to an immutable SHA-256 hash chain:
$$H_i = \text{SHA-256}(\text{Index}_i \parallel \text{Timestamp}_i \parallel \text{Caller}_i \parallel \text{PromptHash}_i \parallel \text{Tokens}_i \parallel \text{Cost}_i \parallel H_{i-1})$$

The ledger verifies its chain integrity programmatically:
```python
from gateway.audit_logger import AuditLedger
ledger = AuditLedger()
# ... invocations ...
assert ledger.verify_integrity() == True
```
Any post-hoc modification to caller parameters, model names, or tokens invalidates all downstream block hashes immediately.
