"""
Specialized SRE Swarm Agent Roles & RBAC Capability Guards
Enforces strict separation of duties across Incident Commander, Diagnostic Investigator,
Security Auditor, and GitOps Reconciler agents.
Author: Shruti Bawase
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, Any, List, Set

from mcp_server.server import TOOL_HANDLERS
from rag.retriever import SRERetriever
from gateway.llm_proxy import LLMGateway
from agent.root_cause_engine import RootCauseEngine
from agent.patch_generator import PatchGenerator
from agent.diff_engine import DiffEngine
from agent.patch_validator import PatchValidator
from agent.slsa_provenance import SLSAProvenanceEngine
from agent.pr_creator import PullRequestCreator
from swarm.blackboard import SwarmBlackboard, IncidentPhase


class AgentCapability(str, Enum):
    READ_TELEMETRY = "read_telemetry"
    SEARCH_RUNBOOKS = "search_runbooks"
    DIAGNOSE_ROOT_CAUSE = "diagnose_root_cause"
    GENERATE_PATCH = "generate_patch"
    SECURITY_AUDIT = "security_audit"
    ATTEST_PROVENANCE = "attest_provenance"
    STAGE_PULL_REQUEST = "stage_pull_request"
    DECLARE_INCIDENT = "declare_incident"


class RBACAuthorizationError(Exception):
    """Raised when an agent attempts an operation outside its assigned RBAC role."""


@dataclass
class SwarmAgentBase:
    agent_id: str
    role_name: str
    capabilities: Set[AgentCapability] = field(default_factory=set)

    def require_capability(self, cap: AgentCapability) -> None:
        if cap not in self.capabilities:
            raise RBACAuthorizationError(
                f"Agent '{self.agent_id}' ({self.role_name}) lacks required capability '{cap.value}'."
            )


class IncidentCommanderAgent(SwarmAgentBase):
    """Coordinates incident intake, phase transitions, and final executive dispatch."""

    def __init__(self, agent_id: str = "commander-1"):
        super().__init__(
            agent_id=agent_id,
            role_name="IncidentCommander",
            capabilities={
                AgentCapability.DECLARE_INCIDENT,
                AgentCapability.READ_TELEMETRY,
            }
        )
        self.gateway = LLMGateway()

    def intake_alert(self, blackboard: SwarmBlackboard, incident_id: str, raw_alert: str) -> str:
        self.require_capability(AgentCapability.DECLARE_INCIDENT)
        sanitized = self.gateway.sanitize_prompt(raw_alert)
        blackboard.init_incident(incident_id, self.agent_id)
        blackboard.write(
            f"{incident_id}:alert",
            {"raw_sanitized": sanitized},
            actor=self.agent_id
        )
        blackboard.transition_phase(incident_id, IncidentPhase.INVESTIGATING, actor=self.agent_id)
        return sanitized


class DiagnosticInvestigatorAgent(SwarmAgentBase):
    """Queries read-only MCP telemetry and Hybrid RAG runbooks to diagnose root cause."""

    def __init__(self, agent_id: str = "investigator-1"):
        super().__init__(
            agent_id=agent_id,
            role_name="DiagnosticInvestigator",
            capabilities={
                AgentCapability.READ_TELEMETRY,
                AgentCapability.SEARCH_RUNBOOKS,
                AgentCapability.DIAGNOSE_ROOT_CAUSE,
            }
        )
        self.retriever = SRERetriever()
        self.root_cause_engine = RootCauseEngine()

    def investigate(self, blackboard: SwarmBlackboard, incident_id: str) -> Dict[str, Any]:
        self.require_capability(AgentCapability.READ_TELEMETRY)
        self.require_capability(AgentCapability.SEARCH_RUNBOOKS)
        self.require_capability(AgentCapability.DIAGNOSE_ROOT_CAUSE)

        alert_entry = blackboard.get_value(f"{incident_id}:alert", {})
        sanitized_alert = alert_entry.get("raw_sanitized", "")

        pod_health = TOOL_HANDLERS["k8s_get_pod_anomalies"]({})
        state_drift = TOOL_HANDLERS["terraform_detect_state_drift"]({})
        runbooks = self.retriever.search(sanitized_alert, top_k=2)

        anomalies = pod_health.get("anomalous_pods", [])
        if anomalies:
            report = self.root_cause_engine.diagnose_pod_anomaly(anomalies[0], runbooks=runbooks)
        else:
            report = self.root_cause_engine.diagnose_drift_anomaly(state_drift, runbooks=runbooks)

        diagnosis_dict = report.to_dict()
        blackboard.write(f"{incident_id}:diagnosis", diagnosis_dict, actor=self.agent_id)
        blackboard.transition_phase(incident_id, IncidentPhase.DIAGNOSED, actor=self.agent_id)
        return diagnosis_dict


class SecurityAuditorAgent(SwarmAgentBase):
    """Audits candidate remediation patches for syntax safety, bounds, and security regressions."""

    def __init__(self, agent_id: str = "auditor-1"):
        super().__init__(
            agent_id=agent_id,
            role_name="SecurityAuditor",
            capabilities={
                AgentCapability.SECURITY_AUDIT,
                AgentCapability.ATTEST_PROVENANCE,
            }
        )
        self.validator = PatchValidator()
        self.slsa_engine = SLSAProvenanceEngine()

    def audit_patch(
        self,
        blackboard: SwarmBlackboard,
        incident_id: str,
        target_file: str,
        original_content: str,
        patched_content: str,
        diff_raw: str,
        key_path: str,
        new_value: Any,
        category: str
    ) -> Dict[str, Any]:
        self.require_capability(AgentCapability.SECURITY_AUDIT)
        self.require_capability(AgentCapability.ATTEST_PROVENANCE)

        val_report = self.validator.validate_patch(
            target_file=target_file,
            original_content=original_content,
            patched_content=patched_content,
            key_path=key_path,
            new_value=new_value
        )

        attestation = None
        if val_report.is_valid:
            att = self.slsa_engine.generate_attestation(
                target_file=target_file,
                patch_diff=diff_raw,
                incident_id=incident_id,
                category=category
            )
            attestation = {
                "verified": att.verified,
                "signature": att.signature,
                "key_id": att.key_id,
                "builder": self.slsa_engine.BUILDER_ID
            }

        audit_result = {
            "passed": val_report.is_valid,
            "errors": val_report.errors,
            "warnings": val_report.warnings,
            "rules_checked": val_report.rules_checked,
            "attestation": attestation
        }
        blackboard.write(f"{incident_id}:security_audit", audit_result, actor=self.agent_id)
        return audit_result


class GitOpsReconcilerAgent(SwarmAgentBase):
    """Generates AST-preserving diffs and stages GitOps pull requests after consensus approval."""

    def __init__(self, agent_id: str = "reconciler-1"):
        super().__init__(
            agent_id=agent_id,
            role_name="GitOpsReconciler",
            capabilities={
                AgentCapability.GENERATE_PATCH,
                AgentCapability.STAGE_PULL_REQUEST,
            }
        )
        self.patch_generator = PatchGenerator()
        self.diff_engine = DiffEngine()
        self.pr_creator = PullRequestCreator()

    def synthesize_candidate_patch(
        self,
        blackboard: SwarmBlackboard,
        incident_id: str,
        target_file: str,
        original_content: str,
        key_path: str,
        proposed_value: Any
    ) -> Dict[str, Any]:
        self.require_capability(AgentCapability.GENERATE_PATCH)

        patch_res = self.patch_generator.create_patch(
            target_file=target_file,
            current_content=original_content,
            key_path=key_path,
            new_value=proposed_value
        )
        diff_summary = self.diff_engine.generate_unified_diff(
            file_path=target_file,
            original_content=original_content,
            modified_content=patch_res.patched_content
        )

        candidate = {
            "target_file": target_file,
            "key_path": key_path,
            "proposed_value": proposed_value,
            "original_content": original_content,
            "patched_content": patch_res.patched_content,
            "diff": diff_summary.to_dict(),
            "diff_markdown": self.diff_engine.format_markdown_diff(diff_summary),
            "success": patch_res.success
        }
        blackboard.write(f"{incident_id}:candidate_patch", candidate, actor=self.agent_id)
        return candidate

    def stage_pull_request(self, blackboard: SwarmBlackboard, incident_id: str) -> Dict[str, Any]:
        self.require_capability(AgentCapability.STAGE_PULL_REQUEST)

        phase = blackboard.get_phase(incident_id)
        if phase != IncidentPhase.CONSENSUS_APPROVED:
            raise PermissionError(
                f"Cannot stage GitOps PR for '{incident_id}': current phase is '{phase}', "
                "expected CONSENSUS_APPROVED."
            )

        diagnosis = blackboard.get_value(f"{incident_id}:diagnosis", {})
        candidate = blackboard.get_value(f"{incident_id}:candidate_patch", {})
        audit = blackboard.get_value(f"{incident_id}:security_audit", {})
        att = audit.get("attestation") or {}

        pr = self.pr_creator.create_remediation_pr(
            incident_id=incident_id,
            component="payment-service",
            category=diagnosis.get("category", "OOMKilled"),
            severity=diagnosis.get("severity", "P1-Critical"),
            summary=diagnosis.get("summary", ""),
            root_cause=diagnosis.get("root_cause_details", ""),
            diff_markdown=candidate.get("diff_markdown", ""),
            evidence=diagnosis.get("evidence", []),
            runbooks=diagnosis.get("matching_runbooks", []),
            slsa_attestation={
                "builder": att.get("builder", "agentic-devsecops-copilot"),
                "source_commit": "main",
                "patch_sha256": candidate.get("diff", {}).get("after_sha256", "unknown")
            }
        )
        pr_dict = pr.to_dict()
        blackboard.write(f"{incident_id}:pull_request", pr_dict, actor=self.agent_id)
        blackboard.transition_phase(incident_id, IncidentPhase.PR_STAGED, actor=self.agent_id)
        return pr_dict
