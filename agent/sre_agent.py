"""
Autonomous SRE Diagnostic Agent & Self-Healing Engine
Orchestrates MCP Tools, RAG Runbooks, Root Cause Analysis, Patch Generation,
Pre-Flight Validation, SLSA Provenance Attestation, and Automated GitOps PRs.
Author: Shruti Bawase
"""

import json
from typing import Dict, Any, Optional
from mcp_server.server import TOOL_HANDLERS
from rag.retriever import SRERetriever
from gateway.llm_proxy import LLMGateway
from agent.root_cause_engine import RootCauseEngine, IncidentCategory, IncidentSeverity
from agent.patch_generator import PatchGenerator
from agent.diff_engine import DiffEngine
from agent.pr_creator import PullRequestCreator
from agent.slsa_provenance import SLSAProvenanceEngine
from agent.patch_validator import PatchValidator


# Sample Helm values.yaml template for payment service
SAMPLE_PAYMENT_VALUES_YAML = """# Helm Values for Payment Service
replicaCount: 3

image:
  repository: acrprodzero.azurecr.io/payment-api
  tag: v1.4.2
  pullPolicy: IfNotPresent

resources:
  limits:
    cpu: 1000m
    memory: 512Mi  # Default allocation
  requests:
    cpu: 250m
    memory: 256Mi

autoscaling:
  enabled: true
  minReplicas: 3
  maxReplicas: 10
  targetCPUUtilizationPercentage: 80
"""


class SREAutonomousAgent:
    """
    Production-grade autonomous agent conducting end-to-end incident diagnosis
    and automated GitOps self-healing remediation.
    """

    def __init__(self):
        self.gateway = LLMGateway()
        self.retriever = SRERetriever()
        self.root_cause_engine = RootCauseEngine()
        self.patch_generator = PatchGenerator()
        self.diff_engine = DiffEngine()
        self.pr_creator = PullRequestCreator()
        self.slsa_engine = SLSAProvenanceEngine()
        self.patch_validator = PatchValidator()

    def diagnose_incident(self, alert_description: str) -> Dict[str, Any]:
        """
        1. Sanitize incoming alert telemetry via LLM Gateway.
        2. Query MCP cluster tools for live system context.
        3. Retrieve matching historical runbooks via Hybrid RAG.
        4. Synthesize root-cause via RootCauseEngine.
        """
        sanitized_alert = self.gateway.sanitize_prompt(alert_description)

        # Call MCP Tools
        pod_health = TOOL_HANDLERS["k8s_get_pod_anomalies"]({})
        state_drift = TOOL_HANDLERS["terraform_detect_state_drift"]({})

        # Retrieve relevant runbooks via Hybrid RAG
        matching_runbooks = self.retriever.search(sanitized_alert, top_k=2)

        # Run Root Cause Analysis
        anomalous_pods = pod_health.get("anomalous_pods", [])
        if anomalous_pods:
            primary_anomaly = anomalous_pods[0]
            diagnosis_rep = self.root_cause_engine.diagnose_pod_anomaly(primary_anomaly, runbooks=matching_runbooks)
        else:
            diagnosis_rep = self.root_cause_engine.diagnose_drift_anomaly(state_drift, runbooks=matching_runbooks)

        diagnosis = {
            "incident_id": diagnosis_rep.incident_id,
            "incident": sanitized_alert,
            "category": diagnosis_rep.category.value,
            "severity": diagnosis_rep.severity.value,
            "confidence": diagnosis_rep.confidence,
            "live_telemetry_source": "Model Context Protocol (MCP) Server",
            "pod_anomalies": anomalous_pods,
            "infrastructure_drift": state_drift,
            "matched_rag_runbooks": matching_runbooks,
            "root_cause": diagnosis_rep.root_cause_details,
            "summary": diagnosis_rep.summary,
            "remediation_target": diagnosis_rep.remediation
        }
        return diagnosis

    def generate_self_healing_pr(self, diagnosis: Dict[str, Any]) -> Dict[str, Any]:
        """
        Executes safe AST patch mutation, pre-flight validation,
        SLSA provenance attestation, and GitOps Pull Request assembly.
        """
        remediation = diagnosis.get("remediation_target")
        target_file = remediation.target_file if remediation else "charts/payment-service/values.yaml"
        target_path = remediation.target_path if remediation else "resources.limits.memory"
        proposed_value = remediation.proposed_value if remediation else "2048Mi"

        original_content = SAMPLE_PAYMENT_VALUES_YAML

        # Step 1: Safe AST Patch Generation
        patch_result = self.patch_generator.create_patch(
            target_file=target_file,
            current_content=original_content,
            key_path=target_path,
            new_value=proposed_value
        )

        # Step 2: Pre-Flight Validation
        val_report = self.patch_validator.validate_patch(
            target_file=target_file,
            original_content=original_content,
            patched_content=patch_result.patched_content,
            key_path=target_path,
            new_value=proposed_value
        )

        # Step 3: Unified Diff Synthesis
        diff_summary = self.diff_engine.generate_unified_diff(
            file_path=target_file,
            original_content=original_content,
            modified_content=patch_result.patched_content
        )
        diff_md = self.diff_engine.format_markdown_diff(diff_summary)

        # Step 4: SLSA Level 3 Provenance Attestation
        attestation = self.slsa_engine.generate_attestation(
            target_file=target_file,
            patch_diff=diff_summary.raw_diff,
            incident_id=diagnosis.get("incident_id", "INC-K8S-001"),
            category=diagnosis.get("category", "OOMKilled"),
            telemetry_summary=diagnosis.get("summary", ""),
            runbooks_used=[rb.get("id") for rb in diagnosis.get("matched_rag_runbooks", []) if "id" in rb]
        )

        # Step 5: Pull Request Assembly
        pr_payload = self.pr_creator.create_remediation_pr(
            incident_id=diagnosis.get("incident_id", "INC-K8S-001"),
            component="payment-service",
            category=diagnosis.get("category", "OOMKilled"),
            severity=diagnosis.get("severity", "P1-Critical"),
            summary=diagnosis.get("summary", ""),
            root_cause=diagnosis.get("root_cause", ""),
            diff_markdown=diff_md,
            evidence=[f"Pod exit code: 137", f"Active memory limit: 512Mi", f"Proposed limit: 2048Mi"],
            runbooks=diagnosis.get("matched_rag_runbooks", []),
            slsa_attestation={
                "builder": self.slsa_engine.BUILDER_ID,
                "source_commit": "main",
                "patch_sha256": diff_summary.after_sha256
            }
        )

        return {
            "pr_title": pr_payload.title,
            "branch": pr_payload.branch_name,
            "diff": diff_summary.raw_diff.strip(),
            "status": "Ready for Senior SRE Approval",
            "slsa_verified": attestation.verified,
            "slsa_signature": attestation.signature[:16],
            "validation_passed": val_report.is_valid,
            "pr_url": pr_payload.html_url,
            "changes_summary": f"+{diff_summary.additions} / -{diff_summary.deletions} lines across {diff_summary.hunks} hunk"
        }
