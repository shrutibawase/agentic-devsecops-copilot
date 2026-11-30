"""
Automated Unit Test Suite for Autonomous Self-Healing Agent & GitOps Engine
Author: Shruti Bawase
"""

import unittest
from agent.root_cause_engine import RootCauseEngine, IncidentCategory, IncidentSeverity
from agent.patch_generator import PatchGenerator
from agent.diff_engine import DiffEngine
from agent.pr_creator import PullRequestCreator
from agent.slsa_provenance import SLSAProvenanceEngine
from agent.patch_validator import PatchValidator


class TestAutonomousSelfHealingAgent(unittest.TestCase):
    def setUp(self):
        self.root_cause_engine = RootCauseEngine()
        self.patch_generator = PatchGenerator()
        self.diff_engine = DiffEngine()
        self.pr_creator = PullRequestCreator()
        self.slsa_engine = SLSAProvenanceEngine()
        self.patch_validator = PatchValidator()

    # --- Root Cause Engine Tests ---
    def test_root_cause_oomkilled_diagnosis(self):
        pod_telemetry = {
            "name": "payment-api-7b89f",
            "namespace": "production",
            "exit_code": 137,
            "reason": "OOMKilled",
            "restarts": 4,
            "memory_limit": "512Mi"
        }
        report = self.root_cause_engine.diagnose_pod_anomaly(pod_telemetry)
        self.assertEqual(report.category, IncidentCategory.OOMKILLED)
        self.assertEqual(report.severity, IncidentSeverity.P1_CRITICAL)
        self.assertGreaterEqual(report.confidence, 0.95)
        self.assertIsNotNone(report.remediation)
        self.assertEqual(report.remediation.target_path, "resources.limits.memory")
        self.assertEqual(report.remediation.proposed_value, "2048Mi")

    def test_root_cause_crashloop_diagnosis(self):
        pod_telemetry = {
            "name": "auth-service-5c91",
            "namespace": "production",
            "exit_code": 1,
            "reason": "CrashLoopBackOff",
            "restarts": 12
        }
        report = self.root_cause_engine.diagnose_pod_anomaly(pod_telemetry)
        self.assertEqual(report.category, IncidentCategory.CRASHLOOP_BACKOFF)
        self.assertEqual(report.severity, IncidentSeverity.P2_HIGH)

    def test_root_cause_drift_diagnosis(self):
        drift_data = {
            "drifted_resources": [
                {
                    "resource": "azurerm_key_vault.kv_app",
                    "type": "azurerm_key_vault",
                    "drift_attribute": "public_network_access_enabled",
                    "expected": False,
                    "actual": True
                }
            ]
        }
        report = self.root_cause_engine.diagnose_drift_anomaly(drift_data)
        self.assertEqual(report.category, IncidentCategory.SECURITY_COMPLIANCE_DRIFT)
        self.assertEqual(report.severity, IncidentSeverity.P1_CRITICAL)
        self.assertIn("public_network_access_enabled", report.remediation.target_path)
        self.assertEqual(report.remediation.proposed_value, False)

    # --- Patch Generator Tests ---
    def test_patch_generator_yaml_indentation_preservation(self):
        yaml_doc = (
            "# Payment service configuration\n"
            "replicaCount: 2\n"
            "resources:\n"
            "  limits:\n"
            "    cpu: 500m\n"
            "    memory: 512Mi  # initial limit\n"
            "  requests:\n"
            "    memory: 256Mi\n"
        )
        res = self.patch_generator.create_patch(
            "charts/payment/values.yaml",
            yaml_doc,
            "resources.limits.memory",
            "2048Mi"
        )
        self.assertTrue(res.success)
        self.assertEqual(res.old_value, "512Mi")
        self.assertIn("memory: 2048Mi  # initial limit", res.patched_content)
        self.assertIn("replicaCount: 2", res.patched_content)

    def test_patch_generator_hcl_attribute_mutation(self):
        hcl_doc = (
            'resource "azurerm_storage_account" "sa" {\n'
            '  name                     = "saprod2026"\n'
            '  public_network_access_enabled = true\n'
            '}\n'
        )
        res = self.patch_generator.create_patch(
            "modules/storage/main.tf",
            hcl_doc,
            "public_network_access_enabled",
            False
        )
        self.assertTrue(res.success)
        self.assertEqual(res.old_value, "true")
        self.assertIn("public_network_access_enabled = false", res.patched_content)

    # --- Diff Engine Tests ---
    def test_diff_engine_canonical_unified_diff(self):
        orig = "replicaCount: 2\nmemory: 512Mi\n"
        mod = "replicaCount: 2\nmemory: 2048Mi\n"
        diff_summary = self.diff_engine.generate_unified_diff("values.yaml", orig, mod)
        self.assertEqual(diff_summary.additions, 1)
        self.assertEqual(diff_summary.deletions, 1)
        self.assertIn("--- a/values.yaml", diff_summary.raw_diff)
        self.assertIn("+++ b/values.yaml", diff_summary.raw_diff)
        self.assertIn("+memory: 2048Mi", diff_summary.raw_diff)

    def test_diff_engine_markdown_formatting(self):
        orig = "a\n"
        mod = "b\n"
        summary = self.diff_engine.generate_unified_diff("config.yaml", orig, mod)
        md = self.diff_engine.format_markdown_diff(summary)
        self.assertIn("```diff", md)
        self.assertIn("Target SHA-256", md)

    # --- Pull Request Creator Tests ---
    def test_pull_request_creation_and_metadata(self):
        pr = self.pr_creator.create_remediation_pr(
            incident_id="INC-K8S-PAYMENT",
            component="payment-service",
            category="OOMKilled",
            severity="P1-Critical",
            summary="Payment container breached cgroup memory threshold",
            root_cause="Exit code 137 triggered by Linux kernel OOM killer",
            diff_markdown="```diff\n-512Mi\n+2048Mi\n```",
            evidence=["Restart count: 5"],
            runbooks=[{"id": "RB-001", "title": "OOMKilled Resolution Runbook"}]
        )
        self.assertIn("fix(payment-service)", pr.title)
        self.assertEqual(pr.branch_name, "remediation/inc-k8s-payment-payment-service")
        self.assertIn("RB-001", pr.body)
        self.assertIn("P1-Critical", pr.body)
        self.assertIn("shrutibawase", pr.reviewers)

    # --- SLSA Provenance Engine Tests ---
    def test_slsa_provenance_generation_and_verification(self):
        attestation = self.slsa_engine.generate_attestation(
            target_file="charts/payment/values.yaml",
            patch_diff="@@ -1 +1 @@\n-512Mi\n+2048Mi",
            incident_id="INC-K8S-001",
            category="OOMKilled",
            source_commit="commit-abc1234",
            runbooks_used=["RB-001-oomkilled"]
        )
        self.assertEqual(attestation.statement["_type"], "https://in-toto.io/Statement/v1")
        self.assertEqual(attestation.statement["predicateType"], "https://slsa.dev/provenance/v1")
        self.assertTrue(self.slsa_engine.verify_attestation(attestation))

        # Test tampering detection
        tampered_attestation = attestation
        tampered_attestation.statement["predicate"]["buildDefinition"]["externalParameters"]["category"] = "ForgedCategory"
        self.assertFalse(self.slsa_engine.verify_attestation(tampered_attestation))

    # --- Patch Validator Tests ---
    def test_patch_validator_valid_patch(self):
        orig = "resources:\n  limits:\n    memory: 512Mi\n"
        mod = "resources:\n  limits:\n    memory: 2048Mi\n"
        report = self.patch_validator.validate_patch(
            "values.yaml", orig, mod, "resources.limits.memory", "2048Mi"
        )
        self.assertTrue(report.is_valid)
        self.assertEqual(len(report.errors), 0)

    def test_patch_validator_catches_tab_indentation_in_yaml(self):
        orig = "resources:\n  limits:\n    memory: 512Mi\n"
        mod = "resources:\n\tlimits:\n\t\tmemory: 2048Mi\n"
        report = self.patch_validator.validate_patch("values.yaml", orig, mod)
        self.assertFalse(report.is_valid)
        self.assertTrue(any("tab characters" in err for err in report.errors))

    def test_patch_validator_blocks_privileged_mode_injection(self):
        orig = "securityContext:\n  runAsNonRoot: true\n"
        mod = "securityContext:\n  runAsNonRoot: true\n  privileged: true\n"
        report = self.patch_validator.validate_patch("values.yaml", orig, mod)
        self.assertFalse(report.is_valid)
        self.assertTrue(any("privileged: true" in err for err in report.errors))

    def test_patch_validator_hcl_mismatched_braces(self):
        orig = 'resource "test" "a" {}\n'
        mod = 'resource "test" "a" {{\n'
        report = self.patch_validator.validate_patch("main.tf", orig, mod)
        self.assertFalse(report.is_valid)
        self.assertTrue(any("Mismatched curly braces" in err for err in report.errors))


if __name__ == "__main__":
    unittest.main()
