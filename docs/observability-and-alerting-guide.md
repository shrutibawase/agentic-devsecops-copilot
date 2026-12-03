# Enterprise Observability, Prometheus Metrics & Alertmanager Integration Guide

**Author**: Shruti Bawase  
**Architecture Spec**: SRE-COPILOT-DAY6-OBS  
**Standards**: OpenMetrics / Prometheus v0.0.4, W3C Trace Context, Alertmanager v4 Webhook Schema  

---

## 1. Observability Architecture Overview

Autonomous remediation systems require first-class telemetry to guarantee auditability, SLO adherence, and operational transparency. The `observability/` package equips the copilot with:

1. **Prometheus Exposition Endpoint (`/metrics`)**: Exposes latency histograms, incident outcome counters, quorum vote distributions, and leader election term gauges.
2. **W3C TraceContext Distributed Tracer**: Generates hierarchical execution spans linking external webhook ingress (`traceparent`) down to MCP queries, Hybrid RAG lookups, AST patch generation, and SLSA signing.
3. **HMAC-Authenticated Webhook Receiver (`POST /webhook/alerts`)**: Natively accepts firing alerts from **Prometheus Alertmanager** and **Azure Monitor Common Alert Schema**.
4. **Grafana Dashboard (`observability/grafana_dashboard.json`)**: Pre-built SRE executive dashboard tracking P95 MTTR, quorum security vetoes, and secret redaction counts.

```mermaid
flowchart LR
    AM["Prometheus Alertmanager\n& Azure Monitor"] -- "POST /webhook/alerts\n(HMAC-SHA256 + traceparent)" --> WH["AlertIngestionController"]
    WH --> SWARM["SwarmOrchestrator"]
    SWARM --> PROM["MetricsRegistry (/metrics)"]
    SWARM --> TRACE["DistributedTracer (W3C Spans)"]
    PROM --> GRAFANA["Grafana SRE Dashboard"]
```

---

## 2. Exported Prometheus Metrics Catalog

| Metric Name | Type | Labels | Description |
|---|---|---|---|
| `copilot_incidents_total` | `counter` | `category`, `outcome` | Total production incidents processed by category (`OOMKilled`, `CrashLoopBackOff`) and final phase (`PR_STAGED`, `CONSENSUS_REJECTED`). |
| `copilot_swarm_consensus_votes_total` | `counter` | `role`, `decision` | Multi-agent vote breakdown (`APPROVE`, `REJECT`, `VETO`) across Swarm roles. |
| `copilot_remediation_latency_seconds` | `histogram` | `category` | End-to-end latency from alert intake through SLSA attestation and GitOps PR staging. |
| `copilot_swarm_leader_term` | `gauge` | *none* | Current Raft-style leader election term number active in the swarm coordinator cluster. |
| `copilot_gateway_secrets_redacted_total` | `counter` | `secret_type` | Count of PII/credentials scrubbed before LLM submission. |

---

## 3. W3C Distributed Tracing Hierarchy

Each `SwarmOrchestrator.resolve_incident()` execution emits a correlated span tree sharing a 128-bit `trace_id`:

- `swarm.resolve_incident` (Root Span)
  - `swarm.leader_election`
  - `swarm.intake_alert`
  - `swarm.investigate_root_cause`
  - `swarm.synthesize_patch`
  - `swarm.security_audit`
  - `swarm.quorum_consensus`

When triggered via `POST /webhook/alerts` with a W3C `traceparent` HTTP header (`00-<trace_id>-<span_id>-01`), the copilot attaches its span tree directly to the upstream monitoring trace.

---

## 4. Configuring Alertmanager Webhook Integration

Add the copilot receiver to your `alertmanager.yml`:

```yaml
receivers:
  - name: agentic-devsecops-copilot
    webhook_configs:
      - url: 'http://copilot-service.sre-ops.svc.cluster.local:9095/webhook/alerts'
        send_resolved: false
        http_config:
          bearer_token_file: /var/run/secrets/copilot/hmac_token
```

Import [observability/grafana_dashboard.json](file:///d:/project/antigravity/agentic-devsecops-copilot/observability/grafana_dashboard.json) into Grafana (`Dashboards -> Import -> Upload JSON`) to monitor live swarm performance.
