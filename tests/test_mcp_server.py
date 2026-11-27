"""
Unit Test Suite for Model Context Protocol (MCP) Server & Diagnostic Tools
Author: Shruti Bawase
"""

import json
import unittest
from mcp_server.server import process_mcp_request
from mcp_server.kql_executor import KQLExecutor
from mcp_server.tf_state_parser import TerraformStateParser
from mcp_server.k8s_client import KubernetesClusterClient
from mcp_server.schemas import (
    PARSE_ERROR,
    INVALID_REQUEST,
    METHOD_NOT_FOUND,
    INVALID_PARAMS
)

class TestMCPServer(unittest.TestCase):
    def test_tools_list_returns_all_registered_tools(self):
        req = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/list"
        }
        res = process_mcp_request(req)
        self.assertEqual(res["jsonrpc"], "2.0")
        self.assertEqual(res["id"], 1)
        self.assertIn("result", res)
        tools = res["result"]["tools"]
        tool_names = [t["name"] for t in tools]
        self.assertIn("k8s_get_cluster_health", tool_names)
        self.assertIn("k8s_get_pod_anomalies", tool_names)
        self.assertIn("terraform_detect_state_drift", tool_names)
        self.assertIn("azure_query_telemetry", tool_names)

    def test_k8s_get_cluster_health_tool_call(self):
        req = {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {
                "name": "k8s_get_cluster_health",
                "arguments": {"namespace": "default"}
            }
        }
        res = process_mcp_request(req)
        self.assertEqual(res["jsonrpc"], "2.0")
        self.assertEqual(res["id"], 2)
        content = json.loads(res["result"]["content"][0]["text"])
        self.assertEqual(content["status"], "healthy")
        self.assertGreater(content["nodes_ready"], 0)

    def test_k8s_get_pod_anomalies_detects_oomkilled(self):
        req = {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": "k8s_get_pod_anomalies",
                "arguments": {"namespace": "all"}
            }
        }
        res = process_mcp_request(req)
        content = json.loads(res["result"]["content"][0]["text"])
        anomalies = content["anomalous_pods"]
        self.assertTrue(any(pod["reason"] == "OOMKilled" for pod in anomalies))
        oom_pod = next(pod for pod in anomalies if pod["reason"] == "OOMKilled")
        self.assertEqual(oom_pod["exit_code"], 137)

    def test_terraform_detect_state_drift_reports_findings(self):
        req = {
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {
                "name": "terraform_detect_state_drift",
                "arguments": {"workspace": "prod"}
            }
        }
        res = process_mcp_request(req)
        content = json.loads(res["result"]["content"][0]["text"])
        self.assertTrue(content["drift_detected"])
        self.assertEqual(content["risk_severity"], "HIGH")

    def test_azure_query_telemetry_returns_records(self):
        req = {
            "jsonrpc": "2.0",
            "id": 5,
            "method": "tools/call",
            "params": {
                "name": "azure_query_telemetry",
                "arguments": {"query": "ContainerLog | where LogEntry has 'OOM'"}
            }
        }
        res = process_mcp_request(req)
        content = json.loads(res["result"]["content"][0]["text"])
        self.assertGreater(content["records_matched"], 0)
        self.assertIn("records", content)

    def test_kql_executor_blocks_destructive_keywords(self):
        executor = KQLExecutor()
        self.assertTrue(executor.validate_query("ContainerLog | take 10"))
        self.assertFalse(executor.validate_query(".drop table ContainerLog"))
        self.assertFalse(executor.validate_query("delete from Table where id=1"))

    def test_invalid_jsonrpc_version_returns_error(self):
        req = {
            "jsonrpc": "1.0",
            "id": 99,
            "method": "tools/list"
        }
        res = process_mcp_request(req)
        self.assertIn("error", res)
        self.assertEqual(res["error"]["code"], INVALID_REQUEST)

    def test_unknown_tool_call_returns_method_not_found(self):
        req = {
            "jsonrpc": "2.0",
            "id": 100,
            "method": "tools/call",
            "params": {
                "name": "non_existent_tool_xyz",
                "arguments": {}
            }
        }
        res = process_mcp_request(req)
        self.assertIn("error", res)
        self.assertEqual(res["error"]["code"], METHOD_NOT_FOUND)

    def test_missing_tool_name_returns_invalid_params(self):
        req = {
            "jsonrpc": "2.0",
            "id": 101,
            "method": "tools/call",
            "params": {}
        }
        res = process_mcp_request(req)
        self.assertIn("error", res)
        self.assertEqual(res["error"]["code"], INVALID_PARAMS)

if __name__ == "__main__":
    unittest.main()
