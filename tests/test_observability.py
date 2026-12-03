"""
Automated Unit Test Suite for Enterprise Observability, Tracing & Webhooks
Author: Shruti Bawase
"""

import json
import hmac
import hashlib
import unittest

from observability.metrics import MetricsRegistry
from observability.tracer import DistributedTracer
from observability.webhook_receiver import AlertIngestionController
from swarm.orchestrator import SwarmOrchestrator


class TestObservability(unittest.TestCase):

    # --- Prometheus Metrics Tests ---
    def test_prometheus_counters_gauges_histograms(self):
        reg = MetricsRegistry()
        reg.incidents_total.inc(category="OOMKilled", outcome="PR_STAGED")
        reg.incidents_total.inc(2.0, category="OOMKilled", outcome="PR_STAGED")
        reg.active_leader_term.set(4)
        reg.remediation_latency_seconds.observe(0.15, category="OOMKilled")
        reg.remediation_latency_seconds.observe(0.75, category="OOMKilled")

        output = reg.export_prometheus_text()
        self.assertIn('# TYPE copilot_incidents_total counter', output)
        self.assertIn('copilot_incidents_total{category="OOMKilled",outcome="PR_STAGED"} 3.0', output)
        self.assertIn('copilot_swarm_leader_term 4.0', output)
        self.assertIn('copilot_remediation_latency_seconds_count{category="OOMKilled"} 2', output)
        self.assertIn('copilot_remediation_latency_seconds_sum{category="OOMKilled"} 0.9', output)

    # --- W3C Distributed Tracer Tests ---
    def test_distributed_tracer_parent_child_propagation(self):
        tracer = DistributedTracer(service_name="test-copilot")
        external_tp = "00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01"

        with tracer.start_as_current_span("root.op", external_traceparent=external_tp) as root:
            with tracer.start_as_current_span("child.op") as child:
                child.add_event("rag.matched", {"doc": "RB-001"})

        spans = tracer.export_spans()
        self.assertEqual(len(spans), 2)
        self.assertEqual(root.trace_id, "4bf92f3577b34da6a3ce929d0e0e4736")
        self.assertEqual(root.parent_span_id, "00f067aa0ba902b7")
        self.assertEqual(child.trace_id, root.trace_id)
        self.assertEqual(child.parent_span_id, root.span_id)
        self.assertEqual(spans[0]["events"][0]["name"], "rag.matched")

    def test_distributed_tracer_records_exception_status(self):
        tracer = DistributedTracer()
        with self.assertRaises(ValueError):
            with tracer.start_as_current_span("failing.op"):
                raise ValueError("simulated failure")

        spans = tracer.export_spans()
        self.assertEqual(spans[0]["status"], "ERROR")
        self.assertEqual(spans[0]["attributes"]["error.type"], "ValueError")

    # --- Webhook Receiver Tests ---
    def test_alertmanager_and_azure_webhook_ingestion(self):
        dispatched = []

        def mock_dispatch(inc_id: str, alert_txt: str):
            dispatched.append((inc_id, alert_txt))
            return {"final_phase": "PR_STAGED", "pull_request": {"html_url": "https://github.com/org/repo/pull/99"}}

        secret = "webhook-zero-trust-secret"
        ctrl = AlertIngestionController(shared_secret=secret, incident_dispatcher=mock_dispatch)

        am_payload = json.dumps({
            "alerts": [
                {
                    "status": "firing",
                    "fingerprint": "fp-oom-001",
                    "labels": {"alertname": "KubePodOOMKilled", "severity": "critical", "pod": "pay-1", "namespace": "prod"},
                    "annotations": {"summary": "Pod terminated with exit code 137"}
                },
                {
                    "status": "resolved",
                    "fingerprint": "fp-resolved",
                    "labels": {"alertname": "OldAlert"}
                }
            ]
        }).encode("utf-8")

        valid_sig = "sha256=" + hmac.new(secret.encode("utf-8"), am_payload, hashlib.sha256).hexdigest()
        resp = ctrl.handle_webhook(am_payload, signature_header=valid_sig)
        self.assertEqual(resp["http_status"], 202)
        self.assertEqual(resp["processed_count"], 1)
        self.assertEqual(dispatched[0][0], "fp-oom-001")

        # Tampered signature rejected with 401
        bad_resp = ctrl.handle_webhook(am_payload, signature_header="sha256=deadbeef")
        self.assertEqual(bad_resp["http_status"], 401)

        # Azure Monitor schema support (unsigned instance)
        az_ctrl = AlertIngestionController(shared_secret=None, incident_dispatcher=mock_dispatch)
        az_payload = json.dumps({
            "data": {
                "essentials": {
                    "monitorCondition": "Fired",
                    "alertId": "/subscriptions/sub1/providers/Microsoft.Insights/alerts/INC-AZ-42",
                    "alertRule": "KeyVaultPublicAccessDrift",
                    "severity": "Sev0",
                    "description": "Public access enabled"
                }
            }
        }).encode("utf-8")
        az_resp = az_ctrl.handle_webhook(az_payload)
        self.assertEqual(az_resp["processed_count"], 1)
        self.assertEqual(dispatched[1][0], "INC-AZ-42")

    # --- End-to-End Instrumented Swarm Test ---
    def test_instrumented_swarm_records_metrics_and_traces(self):
        reg = MetricsRegistry()
        tracer = DistributedTracer()
        swarm = SwarmOrchestrator(metrics=reg, tracer=tracer)

        res = swarm.resolve_incident("INC-OBS-777", "Pod payment-api OOMKilled exit 137")
        self.assertEqual(res["final_phase"], "PR_STAGED")
        self.assertIn("trace_id", res)

        trace_spans = tracer.get_trace(res["trace_id"])
        span_names = {s["name"] for s in trace_spans}
        self.assertTrue({
            "swarm.resolve_incident",
            "swarm.leader_election",
            "swarm.intake_alert",
            "swarm.investigate_root_cause",
            "swarm.synthesize_patch",
            "swarm.security_audit",
            "swarm.quorum_consensus"
        }.issubset(span_names))

        prom_text = reg.export_prometheus_text()
        self.assertIn('copilot_incidents_total{category="OOMKilled",outcome="PR_STAGED"} 1.0', prom_text)
        self.assertIn('copilot_swarm_consensus_votes_total{role="SecurityAuditor",decision="APPROVE"} 1.0', prom_text)


if __name__ == "__main__":
    unittest.main()
