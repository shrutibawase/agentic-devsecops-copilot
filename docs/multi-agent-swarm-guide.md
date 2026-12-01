# Multi-Agent SRE Swarm Orchestration & Consensus Protocol Guide

**Author**: Shruti Bawase  
**Architecture Spec**: SRE-COPILOT-DAY5-SWARM  
**Coordination Model**: Shared Blackboard CAS + Raft-Inspired Leader Election + Security Veto Quorum  

---

## 1. Why Multi-Agent Swarm Orchestration?

Single-agent remediation architectures suffer from three critical production failure modes:
1. **Unchecked Monolithic Authority**: If a single AI agent diagnoses, edits YAML, and opens PRs unchecked, hallucinated parameter changes can pass straight to code review.
2. **Split-Brain Concurrent Remediations**: Multiple regional copilot instances handling an outage simultaneously can open conflicting Git branches and overwrite each other's diagnostics.
3. **Zero Separation of Duties**: Compliance standards (SOC 2, ISO 27001, NIST SP 800-207) mandate distinct roles between **Diagnoser**, **Patch Author**, and **Security Auditor**.

The **Swarm Orchestration Layer (`swarm/`)** resolves all three via distributed systems primitives.

---

## 2. Swarm Architecture Topology

```mermaid
flowchart TB
    subgraph ELECTION["🗳️ Leader Election & Fencing"]
        PRIMARY["commander-primary\n(Priority: 100)"]
        STANDBY1["commander-standby-1\n(Priority: 80)"]
        STANDBY2["commander-standby-2\n(Priority: 60)"]
    end

    subgraph BUS["📨 Typed Event Message Bus"]
        TOPICS["Topics: incident.detected | incident.diagnosed | remediation.pr_staged"]
        DLQ["Dead-Letter Queue (DLQ)"]
    end

    subgraph AGENTS["🤖 Specialized RBAC Agents"]
        CMD["IncidentCommanderAgent\n(Intake + Phase Transitions)"]
        INV["DiagnosticInvestigatorAgent\n(MCP Telemetry + Hybrid RAG)"]
        REC["GitOpsReconcilerAgent\n(AST Patching + PR Staging)"]
        AUD["SecurityAuditorAgent\n(6-Rule Validator + SLSA L3 + VETO)"]
    end

    subgraph STATE["🗂️ Shared Blackboard State Machine"]
        BB["Compare-And-Swap (CAS) Store\nPhase: DETECTED -> INVESTIGATING -> DIAGNOSED -> SECURITY_REVIEW -> CONSENSUS -> PR_STAGED"]
    end

    ELECTION -- "Monotonic Fencing Token" --> CMD
    CMD --> BUS
    INV --> BUS
    REC --> BUS
    AUD --> BUS
    AGENTS <--> BB
```

---

## 3. Distributed Safety Primitives

### 3.1 Leader Election & Monotonic Fencing Tokens (`swarm/leader_election.py`)
- Coordinator nodes (`commander-primary`, `commander-standby-1`, `commander-standby-2`) participate in quorum election ($\lfloor N/2 \rfloor + 1$ healthy nodes required).
- Winning leader acquires a time-bounded `LeaderLease` paired with a **strictly monotonic `fencing_token`**.
- On primary node failure or heartbeat timeout, a standby node wins a higher term and higher `fencing_token`. Stale writes from partitioned leaders are rejected with `FencingTokenError`.

### 3.2 Blackboard State Machine & Optimistic Concurrency (`swarm/blackboard.py`)
- All incident context is stored in `SwarmBlackboard` with versioned keys.
- Concurrent writes supply `expected_version`; stale writers trigger `ConcurrencyConflictError`.
- Incident phases follow a strict deterministic state machine (`DETECTED -> INVESTIGATING -> DIAGNOSED -> SECURITY_REVIEW -> CONSENSUS_APPROVED -> PR_STAGED -> RESOLVED`), blocking out-of-order phase jumps.

### 3.3 Specialized Agent RBAC Guards (`swarm/roles.py`)

| Swarm Agent Role | Permitted Capabilities | Strictly Prohibited Actions |
|---|---|---|
| **IncidentCommanderAgent** | `declare_incident`, `read_telemetry` | Patch synthesis, SLSA signing, PR staging |
| **DiagnosticInvestigatorAgent** | `read_telemetry`, `search_runbooks`, `diagnose_root_cause` | Patch mutation, PR creation |
| **GitOpsReconcilerAgent** | `generate_patch`, `stage_pull_request` | Security auditing, bypassing consensus gate |
| **SecurityAuditorAgent** | `security_audit`, `attest_provenance`, **Security VETO** | Patch modification, PR creation |

### 3.4 Quorum Consensus & Security Veto (`swarm/consensus.py`)
- Candidate patches enter a formal quorum vote across all 4 swarm members (default quorum: 3/4 approvals).
- **`SecurityAuditorAgent` holds exclusive `VoteDecision.VETO` authority**: if any syntax error, out-of-bounds memory change, or `privileged: true` injection is detected, a single `VETO` transitions the incident to `CONSENSUS_REJECTED` and halts PR creation immediately—even if the other 3 agents voted `APPROVE`.

---

## 4. Running Swarm Mode

Invoke the multi-agent swarm orchestration pipeline from the CLI:

```bash
python cli.py --swarm
```

Or programmatically via Python:

```python
from swarm.orchestrator import SwarmOrchestrator

orchestrator = SwarmOrchestrator()
result = orchestrator.resolve_incident(
    incident_id="INC-PROD-501",
    raw_alert="CRITICAL: payment-api OOMKilled (Exit Code 137) in production"
)
print(result["final_phase"], result["consensus"]["approved"])
```
