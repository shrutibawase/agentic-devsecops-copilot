# Autonomous Self-Healing & GitOps Pull Request Remediation Guide

**Author**: Shruti Bawase  
**Architecture Spec**: SRE-COPILOT-DAY4-SPEC  
**Compliance Standard**: SLSA Level 3 Provenance & Zero-Trust GitOps  

---

## 1. Executive Summary & Design Philosophy

In modern cloud-native architectures, on-call Site Reliability Engineers (SREs) frequently spend 60–70% of incident response time diagnosing well-understood, deterministic failure patterns:
- **OOMKilled (Exit Code 137)** caused by organic traffic growth breaching container cgroup memory limits.
- **Security Drift** where cloud resources (e.g., Azure Key Vault, Storage Accounts) are inadvertently opened to the public internet during manual emergency triage.
- **CrashLoopBackOff** caused by configuration parameter omissions.

The **Agentic DevSecOps Copilot** shifts incident operations from **"Human-in-the-Triage-Loop"** to **"Human-in-the-Approval-Loop"**:
1. The autonomous agent detects, correlates, diagnoses, and generates remediation diffs in **under 45 seconds**.
2. Remediations are strictly gated behind isolated Git branches and **GitHub Pull Requests** with automated pre-flight validation and **SLSA Level 3 cryptographic provenance**.
3. Zero mutations occur directly on live clusters; production deployment is driven strictly via declarative GitOps pipelines (e.g., ArgoCD or Flux) once an authorized engineer signs off.

---

## 2. End-to-End Self-Healing Workflow

```mermaid
sequenceDiagram
    autonumber
    actor Cluster as Kubernetes / Azure
    participant MCP as MCP Server
    participant Gateway as LLMOps Gateway
    participant RAG as Hybrid RAG Engine
    participant RCE as Root Cause Engine
    participant PatchGen as Patch Generator
    participant Validator as Patch Validator
    participant SLSA as SLSA Attestation
    participant PR as GitOps PR Engine
    actor SRE as Senior SRE Reviewer
    participant GitOps as ArgoCD / Flux

    Cluster->>MCP: Pod OOMKilled (Exit 137) / Drift Alert
    MCP->>Gateway: Forward raw telemetry stream
    Gateway->>Gateway: PII & Secret Scrubbing (Zero-Leakage)
    Gateway->>RAG: Hybrid Search (BM25 + Dense RRF)
    RAG-->>Gateway: Matched Runbooks (RB-001-oomkilled)
    Gateway->>RCE: Synthesize Diagnostic Telemetry
    RCE->>RCE: Compute Root Cause & Remediation Target
    RCE->>PatchGen: Mutate Helm values.yaml (512Mi -> 2048Mi)
    PatchGen->>Validator: Pre-flight syntax & resource sanity check
    Validator-->>PatchGen: Validation PASSED (6/6 rules)
    PatchGen->>SLSA: Generate in-toto & SLSA v1.0 Attestation
    SLSA-->>PR: Cryptographic HMAC-SHA256 signature
    PR->>PR: Push isolated branch & submit GitHub PR
    PR-->>SRE: PR Alert with diff, runbooks & checklist
    SRE->>PR: SRE Peer Review & Approval
    PR->>GitOps: Merge to main -> GitOps Sync to Cluster
```

---

## 3. Core Engine Architecture

### 3.1 Root Cause Synthesis Engine (`agent/root_cause_engine.py`)
The diagnostic engine extracts structured failure signatures from raw cluster telemetry and kernel signals:

| Signal / Exit Code | Classification | Severity | Diagnostic Mechanism | Default Automated Remediation |
|---|---|---|---|---|
| **Exit Code 137** | `OOMKilled` | P1-Critical | Cgroup memory quota exceeded; kernel `SIGKILL` | Increase `resources.limits.memory` by 4x multiplier |
| **Exit Code 1** | `CrashLoopBackOff` | P2-High | Application uncaught exception or fatal startup error | Enable `env.DEBUG_LOGGING: true` in deployment manifest |
| **Exit Code 143** | `ResourceStarvation` | P3-Medium | Pod evicted due to node pressure (`SIGTERM`) | Adjust node affinity and pod disruption budgets |
| **Exit Code 126 / 127** | `ContainerStartFailure` | P2-High | Non-executable binary or missing entrypoint | Audit base container image layers and entrypoint commands |
| **Exit Code 139** | `CrashLoopBackOff` | P1-Critical | Segmentation violation (`SIGSEGV`) in native modules | Flag for core dump analysis and urgent developer review |
| **IaC State Drift** | `SecurityComplianceDrift` | P1-Critical | Out-of-band portal modification altering network security | Revert attribute in Terraform configuration (`modules/*.tf`) |

### 3.2 Indentation-Preserving Patch Generator (`agent/patch_generator.py`)
Traditional YAML serializers reformat the entire document, stripping comments, reordering keys, and breaking multi-document files. Our AST-guided patcher:
- Tracks indentation stacks (`expected_indent_stack`) to descend precisely to keys like `resources.limits.memory`.
- Updates only the target value while preserving original indentation, blank lines, and trailing comments (`# initial limit`).
- Seamlessly handles Terraform HCL attribute assignments (`public_network_access_enabled = false`).

### 3.3 Pre-Flight Patch Validator (`agent/patch_validator.py`)
No code patch is submitted without passing all 6 safety invariants:
1. **Non-Empty Content Check**: Asserts patched file size is valid.
2. **Delta Non-Regression Check**: Ensures proposed patch is not an identical no-op.
3. **Syntax Integrity**: Validates YAML (blocks tabs `\t`) and Terraform HCL (asserts balanced braces `{}` and brackets `[]`).
4. **Kubernetes Memory Sanity**: Prevents allocations lower than 64 MiB or larger than node cluster threshold (32 GiB).
5. **Replica Scaling Caps**: Guards against zero replicas or runaway scaling (>100 replicas).
6. **Security Privilege Prevention**: Explicitly detects and blocks unauthorized injection of `privileged: true` or `hostNetwork: true`.

---

## 4. Supply Chain Security: SLSA Level 3 Provenance

Every automated pull request contains an **in-toto v1.0 Statement** adhering to the **SLSA v1.0 Provenance Specification**:

```json
{
  "_type": "https://in-toto.io/Statement/v1",
  "subject": [
    {
      "name": "charts/payment-service/values.yaml",
      "digest": {
        "sha256": "825b1ee380ff9dc6..."
      }
    }
  ],
  "predicateType": "https://slsa.dev/provenance/v1",
  "predicate": {
    "buildDefinition": {
      "buildType": "https://agentic-devsecops-copilot.shrutibawase.dev/sre-remediation/v1",
      "externalParameters": {
        "incidentId": "INC-K8S-PAYMENT",
        "category": "OOMKilled",
        "sourceCommit": "main",
        "model": "agentic-sre-engine-v1"
      },
      "internalParameters": {
        "telemetryDigest": "4a7b293c...",
        "referencedRunbooks": ["RB-001-oomkilled"]
      }
    },
    "runDetails": {
      "builder": {
        "id": "https://github.com/shrutibawase/agentic-devsecops-copilot/agent@v1.0.0"
      }
    }
  }
}
```

Attestations are cryptographically signed using HMAC-SHA256 with the copilot's private audit key, guaranteeing non-repudiation and software supply chain integrity.

---

## 5. Standard Operating Procedure for Reviewers

When a remediation pull request is received by the SRE team:
1. **Review Diff**: Examine the proposed resource or configuration changes in the PR description.
2. **Verify SLSA Attestation**: Confirm the cryptographic signature matches the pipeline build.
3. **Check Pre-Flight Tests**: Ensure automated CI checks have passed.
4. **Approve & Merge**: Senior SRE clicks **Merge**. ArgoCD immediately synchronizes the new manifest to the target cluster without manual `kubectl` intervention.
