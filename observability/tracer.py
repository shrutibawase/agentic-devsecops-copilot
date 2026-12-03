"""
W3C TraceContext Distributed Tracer & Span Collector
Provides OpenTelemetry-compatible hierarchical span tracking, W3C traceparent
propagation headers, and microsecond latency accounting for SRE agent pipelines.
Author: Shruti Bawase
"""

import secrets
import time
import threading
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional, Iterator


@dataclass
class TraceSpan:
    name: str
    trace_id: str
    span_id: str
    parent_span_id: Optional[str]
    start_time_ns: int
    end_time_ns: Optional[int] = None
    status: str = "OK"
    attributes: Dict[str, Any] = field(default_factory=dict)
    events: List[Dict[str, Any]] = field(default_factory=list)

    @property
    def duration_ms(self) -> float:
        if self.end_time_ns is None:
            return 0.0
        return round((self.end_time_ns - self.start_time_ns) / 1_000_000.0, 3)

    def traceparent(self) -> str:
        """Returns W3C traceparent header: 00-<trace_id>-<span_id>-01"""
        return f"00-{self.trace_id}-{self.span_id}-01"

    def add_event(self, name: str, attributes: Optional[Dict[str, Any]] = None) -> None:
        self.events.append({
            "name": name,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "attributes": attributes or {}
        })

    def set_attribute(self, key: str, value: Any) -> None:
        self.attributes[key] = value

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "trace_id": self.trace_id,
            "span_id": self.span_id,
            "parent_span_id": self.parent_span_id,
            "duration_ms": self.duration_ms,
            "status": self.status,
            "attributes": self.attributes,
            "events": self.events,
        }


class DistributedTracer:
    """
    Thread-safe distributed tracer implementing W3C Trace Context propagation.
    """

    def __init__(self, service_name: str = "agentic-devsecops-copilot"):
        self.service_name = service_name
        self._lock = threading.Lock()
        self._local = threading.local()
        self._completed_spans: List[TraceSpan] = []

    def _get_stack(self) -> List[TraceSpan]:
        if not hasattr(self._local, "span_stack"):
            self._local.span_stack = []
        return self._local.span_stack

    @staticmethod
    def parse_traceparent(header: str) -> Optional[Dict[str, str]]:
        """Parses W3C traceparent header '00-<32hex>-<16hex>-<2hex>'."""
        parts = header.strip().split("-")
        if len(parts) != 4:
            return None
        version, trace_id, parent_id, flags = parts
        if len(version) != 2 or len(trace_id) != 32 or len(parent_id) != 16 or len(flags) != 2:
            return None
        return {
            "version": version,
            "trace_id": trace_id,
            "parent_span_id": parent_id,
            "flags": flags
        }

    @contextmanager
    def start_as_current_span(
        self,
        name: str,
        attributes: Optional[Dict[str, Any]] = None,
        external_traceparent: Optional[str] = None
    ) -> Iterator[TraceSpan]:
        stack = self._get_stack()
        parent_span = stack[-1] if stack else None

        if parent_span:
            trace_id = parent_span.trace_id
            parent_span_id = parent_span.span_id
        elif external_traceparent:
            parsed = self.parse_traceparent(external_traceparent)
            if parsed:
                trace_id = parsed["trace_id"]
                parent_span_id = parsed["parent_span_id"]
            else:
                trace_id = secrets.token_hex(16)
                parent_span_id = None
        else:
            trace_id = secrets.token_hex(16)
            parent_span_id = None

        span_attrs = {"service.name": self.service_name}
        if attributes:
            span_attrs.update(attributes)

        span = TraceSpan(
            name=name,
            trace_id=trace_id,
            span_id=secrets.token_hex(8),
            parent_span_id=parent_span_id,
            start_time_ns=time.perf_counter_ns(),
            attributes=span_attrs
        )
        stack.append(span)
        try:
            yield span
        except Exception as ex:
            span.status = "ERROR"
            span.set_attribute("error.type", type(ex).__name__)
            span.set_attribute("error.message", str(ex))
            raise
        finally:
            span.end_time_ns = time.perf_counter_ns()
            stack.pop()
            with self._lock:
                self._completed_spans.append(span)

    def get_trace(self, trace_id: str) -> List[Dict[str, Any]]:
        with self._lock:
            return [s.to_dict() for s in self._completed_spans if s.trace_id == trace_id]

    def export_spans(self) -> List[Dict[str, Any]]:
        with self._lock:
            return [s.to_dict() for s in self._completed_spans]

    def clear(self) -> None:
        with self._lock:
            self._completed_spans.clear()


GLOBAL_TRACER = DistributedTracer()
