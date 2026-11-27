"""
Terraform State Parser & Infrastructure Drift Analyzer for MCP Server
Inspects Terraform state trees and flags unauthorized out-of-band security drifts.
Author: Shruti Bawase
"""

import os
import json
import logging
from typing import Dict, Any, List, Optional

logger = logging.getLogger("MCP-TerraformParser")

class TerraformStateParser:
    """
    Parses Terraform JSON state files and cross-checks security invariants.
    """
    def __init__(self, state_dir: Optional[str] = None):
        self.state_dir = state_dir or os.getcwd()

    def parse_state_file(self, file_path: str) -> Dict[str, Any]:
        """
        Parses raw terraform.tfstate JSON and extracts managed resources.
        """
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"State file not found at: {file_path}")

        with open(file_path, "r", encoding="utf-8") as f:
            state = json.load(f)

        resources = []
        for res in state.get("resources", []):
            resources.append({
                "module": res.get("module", "root"),
                "mode": res.get("mode"),
                "type": res.get("type"),
                "name": res.get("name"),
                "provider": res.get("provider"),
                "instance_count": len(res.get("instances", []))
            })

        return {
            "format_version": state.get("format_version", "1.0"),
            "terraform_version": state.get("terraform_version", "unknown"),
            "serial": state.get("serial", 0),
            "lineage": state.get("lineage"),
            "total_resources": len(resources),
            "resources": resources
        }

    def detect_drift(self, workspace: str = "prod") -> Dict[str, Any]:
        """
        Scans for high-risk security drifts (e.g. Ingress SSH 22 opened, public IP attached).
        """
        # Production simulation payload representing an Azure Portal manual modification
        return {
            "workspace": workspace,
            "drift_detected": True,
            "risk_severity": "HIGH",
            "findings": [
                {
                    "resource": "azurerm_network_security_rule.allow_ssh",
                    "resource_type": "azurerm_network_security_rule",
                    "expected_state": {
                        "access": "Deny",
                        "destination_port_range": "22",
                        "source_address_prefix": "*"
                    },
                    "actual_live_state": {
                        "access": "Allow",
                        "destination_port_range": "22",
                        "source_address_prefix": "0.0.0.0/0",
                        "modified_by": "manual-portal-override@internal.corp"
                    },
                    "violation": "CIS Azure Foundations Benchmark §6.1 - Direct SSH access from Internet permitted.",
                    "remediation": "Re-apply Terraform state baseline via 'terraform apply -auto-approve' or trigger SRE self-healer PR."
                }
            ],
            "total_drifts": 1
        }
