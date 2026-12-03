"""
Prometheus Exposition Metrics Registry
Implements thread-safe Counter, Gauge, and Histogram primitives with label sets
and standard Prometheus text format (version 0.0.4) serialization.
Author: Shruti Bawase
"""

import threading
from typing import Dict, Tuple, List, Iterable, Optional


def _format_labels(label_items: Tuple[Tuple[str, str], ...]) -> str:
    if not label_items:
        return ""
    pairs = [f'{k}="{str(v).replace(chr(34), chr(92) + chr(34))}"' for k, v in label_items]
    return "{" + ",".join(pairs) + "}"


class Counter:
    def __init__(self, name: str, help_text: str, label_names: Optional[Iterable[str]] = None):
        self.name = name
        self.help_text = help_text
        self.label_names = tuple(label_names or ())
        self._lock = threading.Lock()
        self._values: Dict[Tuple[Tuple[str, str], ...], float] = {}

    def _key(self, labels: Dict[str, str]) -> Tuple[Tuple[str, str], ...]:
        if set(labels.keys()) != set(self.label_names):
            raise ValueError(f"Expected labels {self.label_names}, got {tuple(labels.keys())}")
        return tuple((k, str(labels[k])) for k in self.label_names)

    def inc(self, amount: float = 1.0, **labels: str) -> float:
        if amount < 0:
            raise ValueError("Counter cannot be decremented.")
        key = self._key(labels)
        with self._lock:
            self._values[key] = self._values.get(key, 0.0) + amount
            return self._values[key]

    def get(self, **labels: str) -> float:
        key = self._key(labels)
        with self._lock:
            return self._values.get(key, 0.0)

    def render(self) -> List[str]:
        lines = [f"# HELP {self.name} {self.help_text}", f"# TYPE {self.name} counter"]
        with self._lock:
            if not self._values and not self.label_names:
                lines.append(f"{self.name} 0")
            for k, v in sorted(self._values.items()):
                lines.append(f"{self.name}{_format_labels(k)} {v}")
        return lines


class Gauge:
    def __init__(self, name: str, help_text: str, label_names: Optional[Iterable[str]] = None):
        self.name = name
        self.help_text = help_text
        self.label_names = tuple(label_names or ())
        self._lock = threading.Lock()
        self._values: Dict[Tuple[Tuple[str, str], ...], float] = {}

    def _key(self, labels: Dict[str, str]) -> Tuple[Tuple[str, str], ...]:
        if set(labels.keys()) != set(self.label_names):
            raise ValueError(f"Expected labels {self.label_names}, got {tuple(labels.keys())}")
        return tuple((k, str(labels[k])) for k in self.label_names)

    def set(self, value: float, **labels: str) -> float:
        key = self._key(labels)
        with self._lock:
            self._values[key] = float(value)
            return self._values[key]

    def inc(self, amount: float = 1.0, **labels: str) -> float:
        key = self._key(labels)
        with self._lock:
            self._values[key] = self._values.get(key, 0.0) + amount
            return self._values[key]

    def dec(self, amount: float = 1.0, **labels: str) -> float:
        return self.inc(-amount, **labels)

    def get(self, **labels: str) -> float:
        key = self._key(labels)
        with self._lock:
            return self._values.get(key, 0.0)

    def render(self) -> List[str]:
        lines = [f"# HELP {self.name} {self.help_text}", f"# TYPE {self.name} gauge"]
        with self._lock:
            if not self._values and not self.label_names:
                lines.append(f"{self.name} 0")
            for k, v in sorted(self._values.items()):
                lines.append(f"{self.name}{_format_labels(k)} {v}")
        return lines


class Histogram:
    DEFAULT_BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0)

    def __init__(
        self,
        name: str,
        help_text: str,
        label_names: Optional[Iterable[str]] = None,
        buckets: Optional[Iterable[float]] = None
    ):
        self.name = name
        self.help_text = help_text
        self.label_names = tuple(label_names or ())
        self.buckets = tuple(sorted(buckets or self.DEFAULT_BUCKETS))
        self._lock = threading.Lock()
        self._counts: Dict[Tuple[Tuple[str, str], ...], Dict[float, int]] = {}
        self._sums: Dict[Tuple[Tuple[str, str], ...], float] = {}
        self._totals: Dict[Tuple[Tuple[str, str], ...], int] = {}

    def _key(self, labels: Dict[str, str]) -> Tuple[Tuple[str, str], ...]:
        if set(labels.keys()) != set(self.label_names):
            raise ValueError(f"Expected labels {self.label_names}, got {tuple(labels.keys())}")
        return tuple((k, str(labels[k])) for k in self.label_names)

    def observe(self, value: float, **labels: str) -> None:
        key = self._key(labels)
        with self._lock:
            if key not in self._counts:
                self._counts[key] = {b: 0 for b in self.buckets}
                self._sums[key] = 0.0
                self._totals[key] = 0
            for b in self.buckets:
                if value <= b:
                    self._counts[key][b] += 1
            self._sums[key] += float(value)
            self._totals[key] += 1

    def render(self) -> List[str]:
        lines = [f"# HELP {self.name} {self.help_text}", f"# TYPE {self.name} histogram"]
        with self._lock:
            for k, bucket_map in sorted(self._counts.items()):
                for b in self.buckets:
                    lbls = k + (("le", str(b)),)
                    lines.append(f"{self.name}_bucket{_format_labels(lbls)} {bucket_map[b]}")
                inf_lbls = k + (("le", "+Inf"),)
                lines.append(f"{self.name}_bucket{_format_labels(inf_lbls)} {self._totals[k]}")
                lines.append(f"{self.name}_sum{_format_labels(k)} {self._sums[k]}")
                lines.append(f"{self.name}_count{_format_labels(k)} {self._totals[k]}")
        return lines


class MetricsRegistry:
    """
    Central Prometheus registry aggregating copilot operational and security metrics.
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._metrics: Dict[str, object] = {}

        # Pre-register core DevSecOps Copilot metrics
        self.incidents_total = self.counter(
            "copilot_incidents_total",
            "Total production incidents processed by category and outcome",
            label_names=("category", "outcome")
        )
        self.swarm_consensus_votes = self.counter(
            "copilot_swarm_consensus_votes_total",
            "Total multi-agent quorum votes by role and decision",
            label_names=("role", "decision")
        )
        self.remediation_latency_seconds = self.histogram(
            "copilot_remediation_latency_seconds",
            "End-to-end MTTR remediation pipeline latency in seconds",
            label_names=("category",)
        )
        self.active_leader_term = self.gauge(
            "copilot_swarm_leader_term",
            "Current elected swarm leader term number"
        )
        self.pii_secrets_redacted = self.counter(
            "copilot_gateway_secrets_redacted_total",
            "Total PII and credentials scrubbed before LLM inference",
            label_names=("secret_type",)
        )

    def counter(self, name: str, help_text: str, label_names: Optional[Iterable[str]] = None) -> Counter:
        with self._lock:
            if name not in self._metrics:
                self._metrics[name] = Counter(name, help_text, label_names)
            return self._metrics[name]  # type: ignore[return-value]

    def gauge(self, name: str, help_text: str, label_names: Optional[Iterable[str]] = None) -> Gauge:
        with self._lock:
            if name not in self._metrics:
                self._metrics[name] = Gauge(name, help_text, label_names)
            return self._metrics[name]  # type: ignore[return-value]

    def histogram(
        self,
        name: str,
        help_text: str,
        label_names: Optional[Iterable[str]] = None,
        buckets: Optional[Iterable[float]] = None
    ) -> Histogram:
        with self._lock:
            if name not in self._metrics:
                self._metrics[name] = Histogram(name, help_text, label_names, buckets)
            return self._metrics[name]  # type: ignore[return-value]

    def export_prometheus_text(self) -> str:
        lines: List[str] = []
        with self._lock:
            metrics = list(self._metrics.values())
        for m in metrics:
            lines.extend(m.render())  # type: ignore[attr-defined]
        return "\n".join(lines) + "\n"


GLOBAL_METRICS = MetricsRegistry()
