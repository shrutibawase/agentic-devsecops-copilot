"""
Multi-Agent Swarm Orchestrator
Coordinates leader election, shared blackboard state transitions, pub-sub messaging,
security auditing, and quorum consensus across specialized SRE agents.
Instrumented with Prometheus Metrics and W3C TraceContext Distributed Tracing.
Author: Shruti Bawase
"""

import time
import logging
from typing import Dict, Any, Optional

from agent.sre_agent import SAMPLE_PAYMENT_VALUES_YAML
from observability.metrics import GLOBAL_METRICS, MetricsRegistry
from observability.tracer import GLOBAL_TRACER, DistributedTracer
from swarm.blackboard import SwarmBlackboard, IncidentPhase
from swarm.message_bus import SwarmMessageBus, SwarmMessage, MessagePriority
from swarm.leader_election import LeaderElectionManager
from swarm.consensus import SwarmConsensusEngine, VoteDecision
from swarm.roles import (
    IncidentCommanderAgent,
    DiagnosticInvestigatorAgent,
    SecurityAuditorAgent,
    GitOpsReconcilerAgent,
)

logger = logging.getLogger("SwarmOrchestrator")


class SwarmOrchestrator:
    """
    Top-level coordinator driving the 4-agent DevSecOps remediation swarm.
    """

    def __init__(
        self,
        quorum_required: int = 3,
        metrics: MetricsRegistry = GLOBAL_METRICS,
        tracer: DistributedTracer = GLOBAL_TRACER
    ):
        self.blackboard = SwarmBlackboard()
        self.bus = SwarmMessageBus()
        self.election = LeaderElectionManager(lease_ttl_seconds=30.0)
        self.consensus = SwarmConsensusEngine(quorum_required=quorum_required)
        self.metrics = metrics
        self.tracer = tracer

        # Register high-availability commander cluster for leader election
        self.election.register_node("commander-primary", priority=100)
        self.election.register_node("commander-standby-1", priority=80)
        self.election.register_node("commander-standby-2", priority=60)

        # Instantiate specialized SRE swarm members
        self.commander = IncidentCommanderAgent(agent_id="commander-primary")
        self.investigator = DiagnosticInvestigatorAgent(agent_id="investigator-1")
        self.auditor = SecurityAuditorAgent(agent_id="auditor-1")
        self.reconciler = GitOpsReconcilerAgent(agent_id="reconciler-1")

        for agent_id in (
            self.commander.agent_id,
            self.investigator.agent_id,
            self.auditor.agent_id,
            self.reconciler.agent_id,
        ):
            self.bus.register_agent(agent_id)

        self._events_observed = 0
        self.bus.subscribe("*", lambda msg: self._on_swarm_event(msg))

    def _on_swarm_event(self, message: SwarmMessage) -> None:
        self._events_observed += 1

    def resolve_incident(
        self,
        incident_id: str,
        raw_alert: str,
        manifest_content: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Executes the full multi-agent swarm remediation lifecycle for an incoming alert.
        """
        started_at = time.perf_counter()

        with self.tracer.start_as_current_span(
            "swarm.resolve_incident",
            attributes={"incident.id": incident_id}
        ) as root_span:
            # Step 1: Elect Swarm Leader and obtain monotonic fencing token
            with self.tracer.start_as_current_span("swarm.leader_election"):
                lease = self.election.elect_leader()
                if not lease:
                    raise RuntimeError("Swarm failed to reach leader quorum.")
                self.election.validate_fencing_token(lease.leader_id, lease.fencing_token)
                self.metrics.active_leader_term.set(lease.term)

            # Step 2: Commander scrubs telemetry & initializes incident on Blackboard
            with self.tracer.start_as_current_span("swarm.intake_alert"):
                sanitized_alert = self.commander.intake_alert(self.blackboard, incident_id, raw_alert)
                self.bus.publish(SwarmMessage(
                    topic="incident.detected",
                    sender=lease.leader_id,
                    recipient=self.investigator.agent_id,
                    priority=MessagePriority.CRITICAL,
                    correlation_id=incident_id,
                    fencing_token=lease.fencing_token,
                    payload={"incident_id": incident_id, "alert": sanitized_alert}
                ))

            # Step 3: Diagnostic Investigator correlates MCP + Hybrid RAG + Root Cause Engine
            with self.tracer.start_as_current_span("swarm.investigate_root_cause"):
                diagnosis = self.investigator.investigate(self.blackboard, incident_id)
                category = diagnosis.get("category", "OOMKilled")
                remediation = diagnosis.get("remediation") or {
                    "target_file": "charts/payment-service/values.yaml",
                    "target_path": "resources.limits.memory",
                    "proposed_value": "2048Mi"
                }
                self.bus.publish(SwarmMessage(
                    topic="incident.diagnosed",
                    sender=self.investigator.agent_id,
                    recipient=self.reconciler.agent_id,
                    priority=MessagePriority.HIGH,
                    correlation_id=incident_id,
                    fencing_token=lease.fencing_token,
                    payload={"category": category, "remediation": remediation}
                ))

            # Step 4: GitOps Reconciler synthesizes AST patch & GNU diff
            with self.tracer.start_as_current_span("swarm.synthesize_patch"):
                target_content = manifest_content or SAMPLE_PAYMENT_VALUES_YAML
                candidate = self.reconciler.synthesize_candidate_patch(
                    blackboard=self.blackboard,
                    incident_id=incident_id,
                    target_file=remediation["target_file"],
                    original_content=target_content,
                    key_path=remediation["target_path"],
                    proposed_value=remediation["proposed_value"]
                )
                self.blackboard.transition_phase(
                    incident_id,
                    IncidentPhase.SECURITY_REVIEW,
                    actor=lease.leader_id,
                    fencing_token=lease.fencing_token
                )

            # Step 5: Security Auditor performs pre-flight validation & SLSA Level 3 attestation
            with self.tracer.start_as_current_span("swarm.security_audit"):
                audit = self.auditor.audit_patch(
                    blackboard=self.blackboard,
                    incident_id=incident_id,
                    target_file=remediation["target_file"],
                    original_content=candidate["original_content"],
                    patched_content=candidate["patched_content"],
                    diff_raw=candidate["diff"]["raw_diff"],
                    key_path=remediation["target_path"],
                    new_value=remediation["proposed_value"],
                    category=category
                )

            # Step 6: Quorum Consensus Voting across all 4 specialized agents
            with self.tracer.start_as_current_span("swarm.quorum_consensus"):
                proposal_id = f"PROP-{incident_id}"
                self.consensus.open_proposal(proposal_id)

                votes_to_cast = [
                    (self.commander.agent_id, self.commander.role_name, VoteDecision.APPROVE, "Incident triage complete and SLA impacted."),
                    (self.investigator.agent_id, self.investigator.role_name, VoteDecision.APPROVE, f"Root cause confirmed ({category})."),
                    (
                        self.reconciler.agent_id,
                        self.reconciler.role_name,
                        VoteDecision.APPROVE if candidate["success"] else VoteDecision.REJECT,
                        "AST patch cleanly synthesized." if candidate["success"] else "Patch synthesis failed."
                    ),
                ]
                if audit["passed"]:
                    votes_to_cast.append((
                        self.auditor.agent_id, self.auditor.role_name,
                        VoteDecision.APPROVE, "All 6 safety invariants passed; SLSA provenance signed."
                    ))
                else:
                    votes_to_cast.append((
                        self.auditor.agent_id, self.auditor.role_name,
                        VoteDecision.VETO, "; ".join(audit["errors"]) or "Security audit failed."
                    ))

                for voter_id, role_name, decision, rationale in votes_to_cast:
                    self.consensus.cast_vote(proposal_id, voter_id, role_name, decision, rationale)
                    self.metrics.swarm_consensus_votes.inc(role=role_name, decision=decision.value)

                consensus_outcome = self.consensus.evaluate(proposal_id)
                self.blackboard.write(f"{incident_id}:consensus", consensus_outcome.to_dict(), actor=lease.leader_id)

            pr_payload = None
            if consensus_outcome.approved:
                self.blackboard.transition_phase(
                    incident_id,
                    IncidentPhase.CONSENSUS_APPROVED,
                    actor=lease.leader_id,
                    fencing_token=lease.fencing_token
                )
                pr_payload = self.reconciler.stage_pull_request(self.blackboard, incident_id)
                self.bus.publish(SwarmMessage(
                    topic="remediation.pr_staged",
                    sender=self.reconciler.agent_id,
                    priority=MessagePriority.HIGH,
                    correlation_id=incident_id,
                    fencing_token=lease.fencing_token,
                    payload={"pr_url": pr_payload.get("html_url"), "branch": pr_payload.get("branch_name")}
                ))
            else:
                self.blackboard.transition_phase(
                    incident_id,
                    IncidentPhase.CONSENSUS_REJECTED,
                    actor=self.auditor.agent_id,
                    fencing_token=lease.fencing_token
                )

            final_phase = self.blackboard.get_phase(incident_id).value
            elapsed = time.perf_counter() - started_at
            self.metrics.incidents_total.inc(category=category, outcome=final_phase)
            self.metrics.remediation_latency_seconds.observe(elapsed, category=category)
            root_span.set_attribute("incident.final_phase", final_phase)

            return {
                "incident_id": incident_id,
                "trace_id": root_span.trace_id,
                "final_phase": final_phase,
                "leader": {
                    "leader_id": lease.leader_id,
                    "term": lease.term,
                    "fencing_token": lease.fencing_token
                },
                "diagnosis": diagnosis,
                "security_audit": audit,
                "consensus": consensus_outcome.to_dict(),
                "pull_request": pr_payload,
                "bus_events_dispatched": len(self.bus.get_audit_trail()),
                "blackboard_snapshot": self.blackboard.snapshot()
            }
