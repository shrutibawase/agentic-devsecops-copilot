"""
FinOps LLM Cost Estimation & Token Accounting Engine
Calculates per-inference costs and enforces monthly budget guardrails across frontier models.
Author: Shruti Bawase
"""

from typing import Dict, Any, Optional

# Pricing rates per 1,000,000 tokens (USD)
MODEL_PRICING: Dict[str, Dict[str, float]] = {
    "gpt-4o": {
        "input_per_m": 2.50,
        "output_per_m": 10.00,
        "cached_per_m": 1.25
    },
    "claude-3-5-sonnet": {
        "input_per_m": 3.00,
        "output_per_m": 15.00,
        "cached_per_m": 1.50
    },
    "gemini-1-5-pro": {
        "input_per_m": 1.25,
        "output_per_m": 5.00,
        "cached_per_m": 0.625
    },
    "llama-3-70b": {
        "input_per_m": 0.59,
        "output_per_m": 0.79,
        "cached_per_m": 0.30
    }
}

class CostTracker:
    """
    Computes real-time inference costs and enforces FinOps spending guardrails.
    """
    def __init__(self, default_model: str = "gpt-4o", budget_threshold_usd: float = 50.0):
        self.default_model = default_model
        self.budget_threshold_usd = budget_threshold_usd
        self.total_input_tokens = 0
        self.total_output_tokens = 0
        self.total_cost_usd = 0.0
        self.call_history: list = []

    def calculate_cost(
        self,
        input_tokens: int,
        output_tokens: int,
        model: Optional[str] = None
    ) -> float:
        """
        Calculates exact dollar cost for a single LLM invocation.
        """
        selected_model = model or self.default_model
        pricing = MODEL_PRICING.get(selected_model, MODEL_PRICING["gpt-4o"])

        input_cost = (input_tokens / 1_000_000.0) * pricing["input_per_m"]
        output_cost = (output_tokens / 1_000_000.0) * pricing["output_per_m"]
        return round(input_cost + output_cost, 6)

    def record_usage(
        self,
        input_tokens: int,
        output_tokens: int,
        model: Optional[str] = None,
        cached_hit: bool = False
    ) -> Dict[str, Any]:
        """
        Records inference metrics, calculates cost, and verifies budget headroom.
        """
        selected_model = model or self.default_model
        cost = 0.0 if cached_hit else self.calculate_cost(input_tokens, output_tokens, selected_model)

        self.total_input_tokens += input_tokens
        self.total_output_tokens += output_tokens
        self.total_cost_usd += cost

        record = {
            "model": selected_model,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "total_tokens": input_tokens + output_tokens,
            "cost_usd": cost,
            "cached_hit": cached_hit,
            "budget_exceeded": self.total_cost_usd > self.budget_threshold_usd
        }
        self.call_history.append(record)
        return record

    def get_summary(self) -> Dict[str, Any]:
        return {
            "total_invocations": len(self.call_history),
            "total_input_tokens": self.total_input_tokens,
            "total_output_tokens": self.total_output_tokens,
            "total_cost_usd": round(self.total_cost_usd, 6),
            "budget_threshold_usd": self.budget_threshold_usd,
            "budget_consumed_percent": round((self.total_cost_usd / self.budget_threshold_usd) * 100, 2) if self.budget_threshold_usd > 0 else 0.0
        }
