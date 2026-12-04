"""
End-to-End Integration & Packaging Security Verification Suite
Exercises live HTTP webhook -> Swarm -> RAG -> Patch -> SLSA -> /metrics pipeline
and enforces Docker/Helm Zero-Trust security invariants.
Author: Shruti Bawase
"""

import os
import json
import hmac
import hashlib
import threading
import unittest
import urllib.request

from observability.metrics import MetricsRegistry
from observability.tracer import DistributedTracer
from observability.webhook_receiver import AlertIngestionController, serve_observability_http
from swarm.orchestrator import SwarmOrchestrator


BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


class TestEndToEndIntegration(unittest.TestCase):

    def test_live_http_webhook_to_swarm_to_prometheus_pipeline(self):
        reg = MetricsRegistry()
        tracer = DistributedTracer()
        swarm = SwarmOrchestrator(metrics=reg, tracer=tracer)
        secret = "e2e-hmac-secret-2026"

        ctrl = AlertIngestionController(
            shared_secret=secret,
            incident_dispatcher=swarm.resolve_incident,
            metrics=reg,
            tracer=tracer
        )

        # Bind ephemeral localhost port (0)
        server = serve_observability_http(ctrl, host="127.0.0.1", port=0)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()

        try:
            # 1. Verify /healthz endpoint
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/healthz", timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                health = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(health["status"], "healthy")

            # 2. Dispatch HMAC-signed Alertmanager firing alert with W3C traceparent
            payload = json.dumps({
                "alerts": [{
                    "status": "firing",
                    "fingerprint": "e2e-oom-999",
                    "labels": {
                        "alertname": "KubePodOOMKilled",
                        "severity": "critical",
                        "pod": "payment-api-e2e",
                        "namespace": "production"
                    },
                    "annotations": {
                        "summary": "Container exited with code 137 due to cgroup limit"
                    }
                }]
            }).encode("utf-8")

            sig = "sha256=" + hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()
            trace_id = "abcdef0123456789abcdef0123456789"
            traceparent = f"00-{trace_id}-1122334455667788-01"

            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/webhook/alerts",
                data=payload,
                headers={
                    "Content-Type": "application/json",
                    "X-Copilot-Signature": sig,
                    "traceparent": traceparent
                },
                method="POST"
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                self.assertEqual(resp.status, 202)
                result = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(result["processed_count"], 1)
                self.assertEqual(result["results"][0]["final_phase"], "PR_STAGED")

            # 3. Verify W3C TraceContext propagated down to child swarm spans
            spans = tracer.get_trace(trace_id)
            self.assertGreaterEqual(len(spans), 7)

            # 4. Scrape /metrics endpoint and verify counters
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/metrics", timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                metrics_text = resp.read().decode("utf-8")
                self.assertIn('copilot_incidents_total{category="OOMKilled",outcome="PR_STAGED"} 1.0', metrics_text)
                self.assertIn('copilot_swarm_leader_term 1.0', metrics_text)
        finally:
            server.shutdown()
            server.server_close()

    def test_docker_and_compose_security_hardening(self):
        with open(os.path.join(BASE_DIR, "Dockerfile"), "r", encoding="utf-8") as f:
            dockerfile = f.read()
        self.assertIn("FROM python:3.13-slim AS builder", dockerfile)
        self.assertIn("USER 10001:10001", dockerfile)
        self.assertIn("HEALTHCHECK", dockerfile)

        with open(os.path.join(BASE_DIR, "docker-compose.yml"), "r", encoding="utf-8") as f:
            compose = f.read()
        self.assertIn("read_only: true", compose)
        self.assertIn("no-new-privileges:true", compose)
        self.assertIn("cap_drop:", compose)

    def test_helm_chart_zero_trust_and_readonly_rbac(self):
        with open(os.path.join(BASE_DIR, "charts", "devsecops-copilot", "Chart.yaml"), "r", encoding="utf-8") as f:
            chart_yaml = f.read()
        self.assertIn("version: 1.0.0", chart_yaml)

        with open(os.path.join(BASE_DIR, "charts", "devsecops-copilot", "values.yaml"), "r", encoding="utf-8") as f:
            values_yaml = f.read()
        self.assertIn("runAsNonRoot: true", values_yaml)
        self.assertIn("allowPrivilegeEscalation: false", values_yaml)
        self.assertIn("readOnlyRootFilesystem: true", values_yaml)

        with open(os.path.join(BASE_DIR, "charts", "devsecops-copilot", "templates", "rbac.yaml"), "r", encoding="utf-8") as f:
            rbac_yaml = f.read()
        self.assertIn('verbs: ["get", "list", "watch"]', rbac_yaml)
        self.assertNotIn('"delete"', rbac_yaml)
        self.assertNotIn('"patch"', rbac_yaml)
        self.assertNotIn('"create"', rbac_yaml)


if __name__ == "__main__":
    unittest.main()
