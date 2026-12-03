"""
Alertmanager & Azure Monitor HTTP Webhook Receiver
Ingests production firing alerts, verifies HMAC-SHA256 webhook signatures,
normalizes payloads into Swarm incidents, and serves /metrics and /healthz endpoints.
Author: Shruti Bawase
"""

import hmac
import hashlib
import json
import uuid
import logging
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Dict, Any, List, Optional, Callable

from observability.metrics import GLOBAL_METRICS, MetricsRegistry
from observability.tracer import GLOBAL_TRACER, DistributedTracer

logger = logging.getLogger("WebhookReceiver")


class AlertIngestionController:
    """
    Framework-agnostic controller normalizing Alertmanager and Azure Monitor payloads
    and dispatching incident remediation pipelines.
    """

    def __init__(
        self,
        shared_secret: Optional[str] = None,
        incident_dispatcher: Optional[Callable[[str, str], Dict[str, Any]]] = None,
        metrics: MetricsRegistry = GLOBAL_METRICS,
        tracer: DistributedTracer = GLOBAL_TRACER
    ):
        self.shared_secret = shared_secret
        self.incident_dispatcher = incident_dispatcher
        self.metrics = metrics
        self.tracer = tracer

    def verify_signature(self, raw_body: bytes, signature_header: Optional[str]) -> bool:
        """
        Validates X-Hub-Signature-256 or X-Copilot-Signature ('sha256=<hex>').
        """
        if not self.shared_secret:
            return True
        if not signature_header:
            return False

        provided = signature_header.strip()
        if provided.startswith("sha256="):
            provided = provided[7:]

        expected = hmac.new(
            self.shared_secret.encode("utf-8"),
            raw_body,
            hashlib.sha256
        ).hexdigest()
        return hmac.compare_digest(expected, provided)

    def normalize_alertmanager_payload(self, payload: Dict[str, Any]) -> List[Dict[str, str]]:
        """
        Extracts firing alerts from Prometheus Alertmanager v4 webhook schema
        or Azure Monitor Common Alert Schema.
        """
        normalized: List[Dict[str, str]] = []

        # Prometheus Alertmanager schema
        if "alerts" in payload and isinstance(payload["alerts"], list):
            for idx, alert in enumerate(payload["alerts"]):
                status = alert.get("status", "firing").lower()
                if status != "firing":
                    continue
                labels = alert.get("labels", {})
                annotations = alert.get("annotations", {})
                inc_id = alert.get("fingerprint") or f"INC-AM-{uuid.uuid4().hex[:8].upper()}"
                alertname = labels.get("alertname", "UnknownAlert")
                severity = labels.get("severity", "critical")
                pod = labels.get("pod", "unknown-pod")
                ns = labels.get("namespace", "default")
                summary = annotations.get("summary") or annotations.get("description") or f"{alertname} firing on {pod}"
                raw_text = f"[{severity.upper()}] {alertname} in namespace {ns} pod {pod}: {summary}"
                normalized.append({"incident_id": inc_id, "alert_text": raw_text, "source": "alertmanager"})

        # Azure Monitor Common Alert Schema
        elif "data" in payload and isinstance(payload["data"], dict) and "essentials" in payload["data"]:
            ess = payload["data"]["essentials"]
            if ess.get("monitorCondition", "Fired").lower() == "fired":
                inc_id = ess.get("alertId", f"INC-AZ-{uuid.uuid4().hex[:8].upper()}").split("/")[-1]
                rule = ess.get("alertRule", "AzureMonitorAlert")
                sev = ess.get("severity", "Sev1")
                desc = ess.get("description", rule)
                normalized.append({
                    "incident_id": inc_id,
                    "alert_text": f"[{sev}] Azure Monitor {rule}: {desc}",
                    "source": "azure_monitor"
                })

        return normalized

    def handle_webhook(
        self,
        raw_body: bytes,
        signature_header: Optional[str] = None,
        traceparent_header: Optional[str] = None
    ) -> Dict[str, Any]:
        if not self.verify_signature(raw_body, signature_header):
            return {"status": "unauthorized", "http_status": 401, "error": "Invalid webhook HMAC signature."}

        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except Exception as ex:
            return {"status": "bad_request", "http_status": 400, "error": f"Invalid JSON payload: {ex}"}

        alerts = self.normalize_alertmanager_payload(payload)
        results = []

        with self.tracer.start_as_current_span(
            "webhook.ingest_alerts",
            attributes={"alerts.firing_count": len(alerts)},
            external_traceparent=traceparent_header
        ):
            for item in alerts:
                if self.incident_dispatcher:
                    outcome = self.incident_dispatcher(item["incident_id"], item["alert_text"])
                    results.append({
                        "incident_id": item["incident_id"],
                        "source": item["source"],
                        "final_phase": outcome.get("final_phase"),
                        "pr_url": (outcome.get("pull_request") or {}).get("html_url")
                    })
                else:
                    results.append({"incident_id": item["incident_id"], "source": item["source"], "queued": True})

        return {
            "status": "accepted",
            "http_status": 202,
            "processed_count": len(results),
            "results": results
        }


def create_http_handler(controller: AlertIngestionController):
    class ObservabilityHTTPHandler(BaseHTTPRequestHandler):
        def _send(self, status: int, content_type: str, body: bytes):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/metrics":
                text = controller.metrics.export_prometheus_text().encode("utf-8")
                self._send(200, "text/plain; version=0.0.4; charset=utf-8", text)
            elif self.path == "/healthz":
                payload = json.dumps({"status": "healthy", "service": "agentic-devsecops-copilot"}).encode("utf-8")
                self._send(200, "application/json", payload)
            else:
                self._send(404, "application/json", b'{"error": "Not found"}')

        def do_POST(self):
            if self.path == "/webhook/alerts":
                length = int(self.headers.get("Content-Length", "0"))
                raw_body = self.rfile.read(length)
                sig = self.headers.get("X-Copilot-Signature") or self.headers.get("X-Hub-Signature-256")
                tp = self.headers.get("traceparent")
                resp = controller.handle_webhook(raw_body, sig, tp)
                http_code = resp.get("http_status", 200)
                self._send(http_code, "application/json", json.dumps(resp).encode("utf-8"))
            else:
                self._send(404, "application/json", b'{"error": "Not found"}')

        def log_message(self, format, *args):
            return

    return ObservabilityHTTPHandler


def serve_observability_http(controller: AlertIngestionController, host: str = "127.0.0.1", port: int = 9095) -> ThreadingHTTPServer:
    handler_cls = create_http_handler(controller)
    server = ThreadingHTTPServer((host, port), handler_cls)
    return server
