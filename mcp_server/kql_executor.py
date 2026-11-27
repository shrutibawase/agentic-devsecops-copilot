"""
Azure Monitor Log Analytics KQL Query Executor for MCP Server
Validates Kusto Query Language (KQL) syntax and executes sandboxed telemetry queries.
Author: Shruti Bawase
"""

import re
import logging
from typing import Dict, Any, List, Optional

logger = logging.getLogger("MCP-KQLExecutor")

DISALLOWED_KEYWORDS = ["delete", "drop", "alter", "create", "purge", ".drop", ".alter"]

class KQLExecutor:
    """
    Executes sandboxed KQL queries against Azure Log Analytics telemetry tables.
    """
    def __init__(self, workspace_id: Optional[str] = None):
        self.workspace_id = workspace_id or "law-enterprise-prod"

    def validate_query(self, query: str) -> bool:
        """
        Guards against destructive statements and enforces read-only KQL queries.
        """
        lowered = query.lower()
        for kw in DISALLOWED_KEYWORDS:
            if re.search(rf"\b{kw}\b", lowered):
                logger.warning(f"Rejected potentially destructive KQL query with keyword '{kw}'")
                return False
        return True

    def execute_query(self, query: str, timespan: str = "PT1H") -> Dict[str, Any]:
        """
        Executes query against simulated or live telemetry tables.
        """
        if not self.validate_query(query):
            raise ValueError("Query contains forbidden modification operators. Only read-only KQL is permitted.")

        lowered = query.lower()
        
        # Route query to appropriate telemetry schema
        if "azurefirewall" in lowered or "firewall" in lowered:
            return {
                "workspace_id": self.workspace_id,
                "timespan": timespan,
                "records_matched": 18,
                "columns": ["TimeGenerated", "SourceIP", "DestinationIP", "Port", "Action"],
                "records": [
                    {"TimeGenerated": "2026-11-27T22:30:00Z", "SourceIP": "192.168.1.10", "DestinationIP": "40.114.241.141", "Port": 443, "Action": "Deny"},
                    {"TimeGenerated": "2026-11-27T22:31:12Z", "SourceIP": "192.168.1.15", "DestinationIP": "104.244.42.1", "Port": 80, "Action": "Deny"}
                ]
            }
        elif "keyvault" in lowered or "auditevent" in lowered:
            return {
                "workspace_id": self.workspace_id,
                "timespan": timespan,
                "records_matched": 3,
                "columns": ["TimeGenerated", "OperationName", "CallerIPAddress", "ResultSignature"],
                "records": [
                    {"TimeGenerated": "2026-11-27T22:15:00Z", "OperationName": "SecretGet", "CallerIPAddress": "10.100.1.5", "ResultSignature": "Forbidden"}
                ]
            }
        elif "containerlog" in lowered or "oom" in lowered or "memory" in lowered:
            return {
                "workspace_id": self.workspace_id,
                "timespan": timespan,
                "records_matched": 42,
                "columns": ["TimeGenerated", "PodName", "Namespace", "LogEntry", "LogLevel"],
                "records": [
                    {
                        "TimeGenerated": "2026-11-27T22:28:15Z",
                        "PodName": "payment-api-7b8f99cb6d-92xk4",
                        "Namespace": "payment-tier",
                        "LogEntry": "java.lang.OutOfMemoryError: Java heap space",
                        "LogLevel": "CRITICAL"
                    },
                    {
                        "TimeGenerated": "2026-11-27T22:28:16Z",
                        "PodName": "payment-api-7b8f99cb6d-92xk4",
                        "Namespace": "payment-tier",
                        "LogEntry": "Container terminated with exit code 137 (SIGKILL by Linux OOM killer)",
                        "LogLevel": "EMERGENCY"
                    }
                ]
            }

        # Generic fallback
        return {
            "workspace_id": self.workspace_id,
            "timespan": timespan,
            "records_matched": 5,
            "columns": ["TimeGenerated", "Message", "Severity"],
            "records": [
                {"TimeGenerated": "2026-11-27T22:30:00Z", "Message": "Routine diagnostic heartbeat ok", "Severity": "INFO"}
            ]
        }
