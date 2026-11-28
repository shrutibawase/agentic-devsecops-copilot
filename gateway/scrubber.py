"""
Zero-Trust Secret & PII Scrubbing Engine for LLMOps Gateway
Prevents accidental leakage of cloud credentials, JWTs, private keys, and IPs to LLM providers.
Author: Shruti Bawase
"""

import re
from typing import Dict, Any, List, Tuple, Optional

# Pre-compiled high-confidence secret and credential regex patterns
SCRUBBING_RULES: List[Tuple[str, str, str]] = [
    # 1. Private Cryptographic Keys
    (
        "PRIVATE_KEY",
        r"-----BEGIN (?:RSA|OPENSSH|DSA|EC|PGP)? PRIVATE KEY[\s\S]+?-----END (?:RSA|OPENSSH|DSA|EC|PGP)? PRIVATE KEY-----",
        "[REDACTED_PRIVATE_KEY]"
    ),
    # 2. Azure Storage Connection Strings & SAS Tokens
    (
        "AZURE_CONN_STRING",
        r"(?i)DefaultEndpointsProtocol=https?;AccountName=[^;]+;AccountKey=[^;]+;[^\s\"']*",
        "[REDACTED_AZURE_STORAGE_CONN_STRING]"
    ),
    (
        "AZURE_SAS_TOKEN",
        r"(?i)sig=[a-zA-Z0-9%_\-\.]{20,}&se=[^\s\"']+",
        "[REDACTED_AZURE_SAS_TOKEN]"
    ),
    # 3. GitHub Personal Access Tokens & App Tokens
    (
        "GITHUB_TOKEN",
        r"(?:ghp|gho|ghu|ghs|ghr)_[a-zA-Z0-9]{36,255}",
        "[REDACTED_GITHUB_TOKEN]"
    ),
    # 4. AWS Access Key IDs and Secrets
    (
        "AWS_ACCESS_KEY",
        r"\b(AKIA|ABIA|ACCA|ASIA)[0-9A-Z]{16}\b",
        "[REDACTED_AWS_ACCESS_KEY]"
    ),
    (
        "AWS_SECRET_KEY",
        r"(?i)aws_secret_access_key\s*[:=]\s*['\"]?([a-zA-Z0-9\/+=]{40})['\"]?",
        "aws_secret_access_key: [REDACTED_AWS_SECRET_KEY]"
    ),
    # 5. JSON Web Tokens (JWT)
    (
        "JWT_TOKEN",
        r"\bey[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b",
        "[REDACTED_JWT_TOKEN]"
    ),
    # 6. Generic Passwords, API Keys, and Secrets in key-value contexts
    (
        "GENERIC_CREDENTIAL",
        r"(?i)(password|passwd|secret|api_key|apikey|bearer|auth_token)\s*[:=]\s*['\"]?([a-zA-Z0-9_\-\.\@\$!#%^&*]{8,})['\"]?",
        r"\1: [REDACTED_SECRET]"
    ),
    # 7. IPv4 Addresses (Preserves loopback / localhost)
    (
        "IPV4_ADDRESS",
        r"\b(?!127\.0\.0\.1)(?:[0-9]{1,3}\.){3}[0-9]{1,3}\b",
        "[REDACTED_IP_ADDRESS]"
    )
]

class SecretScrubber:
    """
    Scans, tokenizes, and redacts sensitive parameters prior to LLM submission.
    """
    def __init__(self, rules: Optional[List[Tuple[str, str, str]]] = None):
        self.rules = rules or SCRUBBING_RULES

    def scrub(self, text: str) -> Tuple[str, Dict[str, int]]:
        """
        Redacts sensitive tokens from input text and returns sanitized text with audit stats.
        """
        sanitized = text
        stats: Dict[str, int] = {}

        for rule_name, pattern, replacement in self.rules:
            matches = len(re.findall(pattern, sanitized))
            if matches > 0:
                sanitized = re.sub(pattern, replacement, sanitized)
                stats[rule_name] = matches

        return sanitized, stats

    def is_clean(self, text: str) -> bool:
        """
        Validates whether text contains any known unredacted secret patterns.
        """
        for _, pattern, _ in self.rules:
            if re.search(pattern, text):
                return False
        return True
