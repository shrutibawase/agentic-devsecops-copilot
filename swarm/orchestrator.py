"""
Multi-Agent Swarm Orchestrator
Coordinates leader election, shared blackboard state transitions, pub-sub messaging,
security auditing, and quorum consensus across specialized SRE agents.
Author: Shruti Bawase
"""

from typing import Dict, Any, Optional
import logging

from agent.sre_agent import SAMPLE_PAYMENT_VALUES_YAML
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

    def __init__(self, quorum_required: int = 3):
        self.blackboard = SwarmBlackboard()
        self.bus = SwarmMessageBus()
        self.election = LeaderElectionManager(lease_ttl_seconds=30.0)
        self.consensus = SwarmConsensusEngine(quorum_required=quorum_required)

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
        # Step 1: Elect Swarm Leader and obtain monotonic fencing token
        lease = self.election.elect_leader()
        if not lease:
            raise RuntimeError("Swarm failed to reach leader quorum.")
        self.election.validate_fencing_token(lease.leader_id, lease.fencing_token)

        # Step 2: Commander scrubs telemetry & initializes incident on Blackboard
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
        diagnosis = self.investigator.investigate(self.blackboard, incident_id)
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
            payload={"category": diagnosis.get("category"), "remediation": remediation}
        ))

        # Step 4: GitOps Reconciler synthesizes AST patch & GNU diff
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
        audit = self.auditor.audit_patch(
            blackboard=self.blackboard,
            incident_id=incident_id,
            target_file=remediation["target_file"],
            original_content=candidate["original_content"],
            patched_content=candidate["patched_content"],
            diff_raw=candidate["diff"]["raw_diff"],
            key_path=remediation["target_path"],
            new_value=remediation["proposed_value"],
            category=diagnosis.get("category", "OOMKilled")
        )

        # Step 6: Quorum Consensus Voting across all 4 specialized agents
        proposal_id = f"PROP-{incident_id}"
        self.consensus.open_proposal(proposal_id)

        self.consensus.cast_vote(
            proposal_id, self.commander.agent_id, self.commander.role_name,
            VoteDecision.APPROVE, "Incident triage complete and SLA impacted."
        )
        self.consensus.cast_vote(
            proposal_id, self.investigator.agent_id, self.investigator.role_name,
            VoteDecision.APPROVE, f"Root cause confirmed ({diagnosis.get('category')})."
        )
        self.consensus.cast_vote(
            proposal_id, self.reconciler.agent_id, self.reconciler.role_name,
            VoteDecision.APPROVE if candidate["success"] else VoteDecision.REJECT,
            "AST patch cleanly synthesized." if candidate["success"] else "Patch synthesis failed."
        )

        if audit["passed"]:
            self.consensus.cast_vote(
                proposal_id, self.auditor.agent_id, self.auditor.role_name,
                VoteDecision.APPROVE, "All 6 safety invariants passed; SLSA provenance signed."
            )
        else:
            self.consensus.cast_vote(
                proposal_id, self.auditor.agent_id, self.auditor.role_name,
                VoteDecision.VETO, "; ".join(audit["errors"]) or "Security audit failed."
            )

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

        return {
            "incident_id": incident_id,
            "final_phase": self.blackboard.get_phase(incident_id).value,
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
