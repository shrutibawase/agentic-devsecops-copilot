# Changelog

All notable engineering milestones for **Agentic DevSecOps & SRE Copilot** (`shrutibawase/agentic-devsecops-copilot`) are documented in this file.

## [1.0.0] - 2026-12-04

### Added — Day 7: Production Packaging, Helm Chart & E2E Release
- Multi-stage non-root `Dockerfile` (`USER 10001:10001`) with `/healthz` check and `.dockerignore`.
- `docker-compose.yml` orchestrating `copilot-service`, `prometheus`, and `grafana` with read-only rootfs and `no-new-privileges`.
- Enterprise Kubernetes Helm Chart (`charts/devsecops-copilot/`) featuring Pod Security Restricted defaults, HPA autoscaling, and strict read-only ClusterRole RBAC (`get`, `list`, `watch`).
- End-to-end integration test suite (`tests/test_e2e.py`) testing live HTTP `/webhook/alerts` -> `SwarmOrchestrator` -> W3C TraceContext -> Prometheus `/metrics`.
- Production Deployment Guide (`docs/production-deployment-guide.md`).

### Added — Day 6: Enterprise Observability, Tracing & Webhooks
- Thread-safe Prometheus text exporter (`observability/metrics.py`) with `Counter`, `Gauge`, and `Histogram`.
- W3C TraceContext distributed tracer (`observability/tracer.py`) tracking hierarchical spans and `traceparent` headers.
- Alertmanager & Azure Monitor HTTP webhook ingestion (`observability/webhook_receiver.py`) with HMAC-SHA256 verification.
- Grafana SRE Operations dashboard JSON (`observability/grafana_dashboard.json`).

### Added — Day 5: Multi-Agent Swarm Orchestration & Leader Election
- Optimistic-concurrency `SwarmBlackboard` state machine with Compare-And-Swap versioning (`swarm/blackboard.py`).
- Typed `SwarmMessageBus` with Dead-Letter Queue (`swarm/message_bus.py`).
- Raft-inspired `LeaderElectionManager` with monotonic fencing tokens (`swarm/leader_election.py`).
- RBAC-isolated SRE swarm roles (`IncidentCommander`, `DiagnosticInvestigator`, `GitOpsReconciler`, `SecurityAuditor`) and quorum consensus with SecurityAuditor veto (`swarm/roles.py`, `swarm/consensus.py`, `swarm/orchestrator.py`).

### Added — Day 4: Autonomous Self-Healing & GitOps Pull Request Engine
- Deterministic `RootCauseEngine` mapping container exit codes (`137`, `1`, `143`, `126`, `127`, `139`) and Terraform drift (`agent/root_cause_engine.py`).
- Indentation-preserving YAML and Terraform HCL patcher (`agent/patch_generator.py`) and GNU unified diff engine (`agent/diff_engine.py`).
- Pre-flight 6-rule safety validator (`agent/patch_validator.py`), GitOps PR orchestrator (`agent/pr_creator.py`), and SLSA Level 3 cryptographic provenance generator (`agent/slsa_provenance.py`).

### Added — Day 3: Zero-Trust LLMOps Security Gateway
- Multi-pattern PII & credential scrubber (`gateway/scrubber.py`), Token Bucket rate limiter (`gateway/rate_limiter.py`), FinOps cost tracker (`gateway/cost_tracker.py`), and SHA-256 hash-chained audit ledger (`gateway/audit_logger.py`).

### Added — Day 2: Enterprise SRE Hybrid RAG Engine
- Recursive markdown chunker (`rag/chunker.py`), Okapi BM25 lexical ranker (`rag/bm25.py`), cosine dense vector store (`rag/vector_store.py`), and Reciprocal Rank Fusion retriever (`rag/hybrid_retriever.py`) over `RB-001`..`RB-004` & `ADR-001`.

### Added — Day 1: Model Context Protocol (MCP) Server
- JSON-RPC 2.0 MCP server (`mcp_server/server.py`, `mcp_server/sse_transport.py`) with sandboxed read-only Kubernetes diagnostics, Terraform drift inspection, and read-only KQL telemetry execution.
