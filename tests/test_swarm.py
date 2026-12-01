"""
Automated Unit Test Suite for Multi-Agent SRE Swarm Orchestration
Author: Shruti Bawase
"""

import unittest
from swarm.blackboard import SwarmBlackboard, IncidentPhase, ConcurrencyConflictError
from swarm.message_bus import SwarmMessageBus, SwarmMessage, MessagePriority
from swarm.leader_election import LeaderElectionManager, FencingTokenError
from swarm.roles import (
    DiagnosticInvestigatorAgent,
    AgentCapability,
    RBACAuthorizationError,
)
from swarm.consensus import SwarmConsensusEngine, VoteDecision
from swarm.orchestrator import SwarmOrchestrator


class TestMultiAgentSwarm(unittest.TestCase):

    # --- Blackboard State Machine Tests ---
    def test_blackboard_cas_optimistic_concurrency(self):
        bb = SwarmBlackboard()
        v1 = bb.write("cfg:key", {"val": 1}, actor="agent-a", expected_version=0)
        self.assertEqual(v1, 1)

        with self.assertRaises(ConcurrencyConflictError):
            bb.write("cfg:key", {"val": 2}, actor="agent-b", expected_version=0)

        v2 = bb.write("cfg:key", {"val": 2}, actor="agent-b", expected_version=1)
        self.assertEqual(v2, 2)

    def test_blackboard_phase_transition_validation(self):
        bb = SwarmBlackboard()
        bb.init_incident("INC-001", "commander-1")
        self.assertEqual(bb.get_phase("INC-001"), IncidentPhase.DETECTED)

        # Cannot jump directly from DETECTED to PR_STAGED
        with self.assertRaises(ValueError):
            bb.transition_phase("INC-001", IncidentPhase.PR_STAGED, "reconciler-1")

        bb.transition_phase("INC-001", IncidentPhase.INVESTIGATING, "commander-1")
        self.assertEqual(bb.get_phase("INC-001"), IncidentPhase.INVESTIGATING)

    # --- Message Bus Tests ---
    def test_message_bus_routing_and_dlq(self):
        bus = SwarmMessageBus()
        bus.register_agent("worker-1")

        delivered = bus.publish(SwarmMessage(
            topic="triage.start",
            sender="commander",
            recipient="worker-1",
            payload={"inc": "INC-1"},
            priority=MessagePriority.HIGH
        ))
        self.assertEqual(delivered, 1)
        self.assertEqual(len(bus.consume_mailbox("worker-1")), 1)
        self.assertEqual(len(bus.get_dead_letters()), 0)

        # Unregistered recipient triggers Dead-Letter Queue
        failed = bus.publish(SwarmMessage(
            topic="triage.start",
            sender="commander",
            recipient="missing-worker",
            payload={}
        ))
        self.assertEqual(failed, 0)
        self.assertEqual(len(bus.get_dead_letters()), 1)

    # --- Leader Election & Fencing Tests ---
    def test_leader_election_failover_and_fencing_tokens(self):
        le = LeaderElectionManager(lease_ttl_seconds=10.0)
        le.register_node("node-a", priority=100)
        le.register_node("node-b", priority=80)
        le.register_node("node-c", priority=60)

        lease1 = le.elect_leader(now=100.0)
        self.assertIsNotNone(lease1)
        self.assertEqual(lease1.leader_id, "node-a")
        self.assertEqual(lease1.fencing_token, 1)

        # Failover when primary becomes unhealthy
        le.mark_node_health("node-a", False)
        lease2 = le.elect_leader(now=102.0)
        self.assertIsNotNone(lease2)
        self.assertEqual(lease2.leader_id, "node-b")
        self.assertEqual(lease2.fencing_token, 2)

        # Old leader with stale fencing token must be rejected
        with self.assertRaises(FencingTokenError):
            le.validate_fencing_token("node-a", 1, now=103.0)

        # Majority quorum loss suspends leadership
        le.mark_node_health("node-b", False)
        self.assertIsNone(le.elect_leader(now=104.0))

    # --- RBAC Role Guard Tests ---
    def test_rbac_capability_enforcement(self):
        inv = DiagnosticInvestigatorAgent()
        inv.require_capability(AgentCapability.DIAGNOSE_ROOT_CAUSE)

        with self.assertRaises(RBACAuthorizationError):
            inv.require_capability(AgentCapability.STAGE_PULL_REQUEST)

    # --- Consensus & Veto Tests ---
    def test_consensus_security_auditor_veto_blocks_quorum(self):
        ce = SwarmConsensusEngine(quorum_required=3)
        ce.cast_vote("prop-1", "cmd-1", "IncidentCommander", VoteDecision.APPROVE, "Ok")
        ce.cast_vote("prop-1", "inv-1", "DiagnosticInvestigator", VoteDecision.APPROVE, "Ok")
        ce.cast_vote("prop-1", "rec-1", "GitOpsReconciler", VoteDecision.APPROVE, "Ok")
        ce.cast_vote("prop-1", "aud-1", "SecurityAuditor", VoteDecision.VETO, "Privileged flag detected")

        outcome = ce.evaluate("prop-1")
        self.assertTrue(outcome.vetoed)
        self.assertFalse(outcome.approved)
        self.assertEqual(outcome.approvals, 3)

        # Non-auditor cannot cast VETO
        with self.assertRaises(PermissionError):
            ce.cast_vote("prop-2", "cmd-1", "IncidentCommander", VoteDecision.VETO, "Unauthorized")

    # --- End-to-End Orchestrator Tests ---
    def test_swarm_orchestrator_end_to_end_resolution(self):
        swarm = SwarmOrchestrator()
        result = swarm.resolve_incident(
            incident_id="INC-E2E-501",
            raw_alert="CRITICAL: payment-api OOMKilled (Exit Code 137) in prod"
        )
        self.assertEqual(result["final_phase"], IncidentPhase.PR_STAGED.value)
        self.assertTrue(result["consensus"]["approved"])
        self.assertTrue(result["security_audit"]["passed"])
        self.assertIsNotNone(result["security_audit"]["attestation"])
        self.assertIsNotNone(result["pull_request"])
        self.assertIn("remediation/inc-e2e-501", result["pull_request"]["branch_name"])

    def test_swarm_orchestrator_vetoes_malicious_manifest(self):
        swarm = SwarmOrchestrator()
        no_delta_manifest = "replicaCount: 2\n"
        result = swarm.resolve_incident(
            incident_id="INC-E2E-VETO",
            raw_alert="Pod payment-api OOMKilled exit 137",
            manifest_content=no_delta_manifest
        )
        self.assertEqual(result["final_phase"], IncidentPhase.CONSENSUS_REJECTED.value)
        self.assertFalse(result["consensus"]["approved"])
        self.assertTrue(result["consensus"]["vetoed"])
        self.assertIsNone(result["pull_request"])


if __name__ == "__main__":
    unittest.main()
