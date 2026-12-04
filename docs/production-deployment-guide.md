# Production Deployment Guide (Docker, Docker Compose & Kubernetes Helm)

**Author**: Shruti Bawase  
**Release Version**: `v1.0.0`  
**Security Posture**: CIS Kubernetes Benchmark, Pod Security Restricted, Zero-Mutation RBAC  

---

## 1. Local Docker & Observability Stack

Launch the full **Agentic DevSecOps Copilot** alongside **Prometheus** and **Grafana** locally:

```bash
export WEBHOOK_SECRET="replace-with-strong-hmac-secret"
docker compose up --build -d
```

### Exposed Services
- **Copilot HTTP Server**: `http://127.0.0.1:9095` (`/healthz`, `/metrics`, `POST /webhook/alerts`)
- **Prometheus UI**: `http://127.0.0.1:9090`
- **Grafana UI**: `http://127.0.0.1:3000` (import `observability/grafana_dashboard.json`)

---

## 2. Production Kubernetes Deployment via Helm

### 2.1 Pre-Requisites
Create the sealed Kubernetes secret holding your webhook HMAC key and GitHub PR token:

```bash
kubectl create namespace sre-ops
kubectl create secret generic copilot-webhook-hmac \
  --namespace sre-ops \
  --from-literal=hmac-secret="<your-hmac-secret>"

kubectl create secret generic copilot-github-pat \
  --namespace sre-ops \
  --from-literal=token="<your-github-fine-grained-pr-token>"
```

### 2.2 Install the Helm Chart

```bash
helm upgrade --install devsecops-copilot ./charts/devsecops-copilot \
  --namespace sre-ops \
  --set replicaCount=2 \
  --set autoscaling.enabled=true
```

---

## 3. Hardened Security Controls

| Control Layer | Implementation | Verification |
|---|---|---|
| **Non-Root Container** | `USER 10001:10001` in `Dockerfile` and `runAsNonRoot: true` in Helm `values.yaml` | Verified in `test_docker_and_compose_security_hardening` |
| **Read-Only Root Filesystem** | `readOnlyRootFilesystem: true` with dedicated `/tmp` `emptyDir` | Verified in `test_helm_chart_zero_trust_and_readonly_rbac` |
| **Privilege Escalation Prevention** | `allowPrivilegeEscalation: false` + `capabilities.drop: [ALL]` | Applied at Pod & Container `securityContext` |
| **Strict Read-Only ClusterRole** | `ClusterRole` grants strictly `["get", "list", "watch"]` on cluster telemetry | Zero write/delete verbs enforced by automated tests |
| **Human-in-the-Loop GitOps** | Remediations strictly target isolated branches & GitHub PRs | Enforced by `SwarmConsensusEngine` & `PullRequestCreator` |
