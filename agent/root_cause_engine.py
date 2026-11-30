"""
Root Cause Synthesis Engine
Deep diagnostic analysis of container exit codes, kernel signals,
and Terraform security drift telemetry.
Author: Shruti Bawase
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, Any, List, Optional
import logging

logger = logging.getLogger("RootCauseEngine")


class IncidentCategory(str, Enum):
    OOMKILLED = "OOMKilled"
    CRASHLOOP_BACKOFF = "CrashLoopBackOff"
    SECURITY_COMPLIANCE_DRIFT = "SecurityComplianceDrift"
    CONTAINER_START_FAILURE = "ContainerStartFailure"
    RESOURCE_STARVATION = "ResourceStarvation"
    NETWORK_DEGRADATION = "NetworkDegradation"
    UNKNOWN = "UnknownIncident"


class IncidentSeverity(str, Enum):
    P1_CRITICAL = "P1-Critical"
    P2_HIGH = "P2-High"
    P3_MEDIUM = "P3-Medium"
    P4_LOW = "P4-Low"


@dataclass
class RemediationTarget:
    target_type: str  # "helm_values", "terraform_hcl", "k8s_manifest"
    target_file: str
    target_path: str  # e.g., "resources.limits.memory" or "public_network_access_enabled"
    proposed_value: Any
    current_value: Optional[Any] = None
    action: str = "update"  # update, revert, scale


@dataclass
class DiagnosisReport:
    incident_id: str
    category: IncidentCategory
    severity: IncidentSeverity
    confidence: float
    summary: str
    root_cause_details: str
    evidence: List[str] = field(default_factory=list)
    remediation: Optional[RemediationTarget] = None
    matching_runbooks: List[Dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "incident_id": self.incident_id,
            "category": self.category.value,
            "severity": self.severity.value,
            "confidence": round(self.confidence, 3),
            "summary": self.summary,
            "root_cause_details": self.root_cause_details,
            "evidence": self.evidence,
            "remediation": {
                "target_type": self.remediation.target_type,
                "target_file": self.remediation.target_file,
                "target_path": self.remediation.target_path,
                "proposed_value": self.remediation.proposed_value,
                "current_value": self.remediation.current_value,
                "action": self.remediation.action
            } if self.remediation else None,
            "matching_runbooks": self.matching_runbooks
        }


class RootCauseEngine:
    """
    Synthesizes multi-source telemetry (Kubernetes anomalies, Terraform drift, KQL logs)
    into deterministic diagnosis reports and remediation plans.
    """

    EXIT_CODE_MAPPINGS = {
        137: (IncidentCategory.OOMKILLED, IncidentSeverity.P1_CRITICAL, "SIGKILL: Process terminated by kernel OOM killer (cgroup limit exceeded)"),
        1: (IncidentCategory.CRASHLOOP_BACKOFF, IncidentSeverity.P2_HIGH, "General error: Application raised unhandled runtime exception"),
        143: (IncidentCategory.RESOURCE_STARVATION, IncidentSeverity.P3_MEDIUM, "SIGTERM: Graceful termination or pod eviction due to node pressure"),
        126: (IncidentCategory.CONTAINER_START_FAILURE, IncidentSeverity.P2_HIGH, "Command cannot execute: Permission denied or non-executable binary"),
        127: (IncidentCategory.CONTAINER_START_FAILURE, IncidentSeverity.P2_HIGH, "Command not found: Missing executable binary or entrypoint mismatch"),
        139: (IncidentCategory.CRASHLOOP_BACKOFF, IncidentSeverity.P1_CRITICAL, "SIGSEGV: Memory segmentation violation or corrupted binary"),
    }

    def __init__(self):
        pass

    def diagnose_pod_anomaly(self, pod_data: Dict[str, Any], runbooks: Optional[List[Dict[str, Any]]] = None) -> DiagnosisReport:
        """
        Diagnoses an anomalous Kubernetes pod based on exit code, restart count, and container states.
        """
        pod_name = pod_data.get("name", "unknown-pod")
        namespace = pod_data.get("namespace", "default")
        exit_code = pod_data.get("exit_code")
        reason = pod_data.get("reason", "")
        restarts = pod_data.get("restarts", 0)
        limits = pod_data.get("memory_limit", "512Mi")

        evidence = [
            f"Namespace: {namespace}",
            f"Pod: {pod_name}",
            f"Restart count: {restarts}",
            f"Reported reason: {reason}",
            f"Reported exit code: {exit_code}",
            f"Active memory limit: {limits}"
        ]

        if exit_code == 137 or reason.upper() == "OOMKILLED":
            category = IncidentCategory.OOMKILLED
            severity = IncidentSeverity.P1_CRITICAL
            confidence = 0.98
            summary = f"Pod {pod_name} terminated by Linux kernel OOM killer (exit code 137)."
            details = (
                f"Container memory consumption breached allocated cgroup quota ({limits}). "
                f"Kernel sent SIGKILL to protect node stability. Restarts recorded: {restarts}."
            )
            remediation = RemediationTarget(
                target_type="helm_values",
                target_file="charts/payment-service/values.yaml",
                target_path="resources.limits.memory",
                proposed_value="2048Mi",
                current_value=limits,
                action="update"
            )
        elif exit_code == 1 or "CrashLoopBackOff" in reason:
            category = IncidentCategory.CRASHLOOP_BACKOFF
            severity = IncidentSeverity.P2_HIGH
            confidence = 0.92
            summary = f"Pod {pod_name} failing continuously in CrashLoopBackOff."
            details = (
                f"Application binary failed initialization or encountered an unhandled exception. "
                f"Exit code {exit_code} with {restarts} consecutive restarts."
            )
            remediation = RemediationTarget(
                target_type="helm_values",
                target_file="charts/payment-service/values.yaml",
                target_path="env.DEBUG_LOGGING",
                proposed_value="true",
                current_value="false",
                action="update"
            )
        elif exit_code in self.EXIT_CODE_MAPPINGS:
            cat, sev, desc = self.EXIT_CODE_MAPPINGS[exit_code]
            category = cat
            severity = sev
            confidence = 0.88
            summary = f"Pod {pod_name} terminated with status {reason} (code {exit_code})."
            details = desc
            remediation = None
        else:
            category = IncidentCategory.UNKNOWN
            severity = IncidentSeverity.P3_MEDIUM
            confidence = 0.50
            summary = f"Pod {pod_name} reported anomalous state ({reason})."
            details = f"Unrecognized exit code {exit_code} or container state."
            remediation = None

        return DiagnosisReport(
            incident_id=f"INC-K8S-{pod_name.upper()}",
            category=category,
            severity=severity,
            confidence=confidence,
            summary=summary,
            root_cause_details=details,
            evidence=evidence,
            remediation=remediation,
            matching_runbooks=runbooks or []
        )

    def diagnose_drift_anomaly(self, drift_data: Dict[str, Any], runbooks: Optional[List[Dict[str, Any]]] = None) -> DiagnosisReport:
        """
        Diagnoses security compliance drift in Terraform state.
        """
        drifted_resources = drift_data.get("drifted_resources", [])
        evidence = []
        high_severity = False

        for r in drifted_resources:
            r_name = r.get("resource", "unknown_resource")
            r_type = r.get("type", "unknown_type")
            drift_attr = r.get("drift_attribute", "attribute")
            expected = r.get("expected")
            actual = r.get("actual")
            evidence.append(f"Resource '{r_name}' ({r_type}): '{drift_attr}' drifted from '{expected}' to '{actual}'")
            if "public" in drift_attr.lower() or "firewall" in drift_attr.lower():
                high_severity = True

        severity = IncidentSeverity.P1_CRITICAL if high_severity else IncidentSeverity.P2_HIGH
        remediation = None

        if drifted_resources:
            first = drifted_resources[0]
            remediation = RemediationTarget(
                target_type="terraform_hcl",
                target_file="modules/security/firewall.tf",
                target_path=first.get("drift_attribute", "public_network_access_enabled"),
                proposed_value=first.get("expected", False),
                current_value=first.get("actual", True),
                action="revert"
            )

        return DiagnosisReport(
            incident_id="INC-SEC-TERRAFORM-DRIFT",
            category=IncidentCategory.SECURITY_COMPLIANCE_DRIFT,
            severity=severity,
            confidence=0.99,
            summary=f"Detected {len(drifted_resources)} out-of-band infrastructure drift violations.",
            root_cause_details=(
                "Infrastructure state diverged from declarative IaC code. "
                "Discovered unauthorized out-of-band manual modification bypassing GitOps pipelines."
            ),
            evidence=evidence,
            remediation=remediation,
            matching_runbooks=runbooks or []
        )
