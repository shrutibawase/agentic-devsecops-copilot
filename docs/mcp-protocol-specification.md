# Model Context Protocol (MCP) Infrastructure Specification

This document establishes the technical specification, data schemas, transport bindings, and zero-trust security architecture for the **Agentic DevSecOps Model Context Protocol (MCP) Server**.

---

## 1. Architectural Philosophy

Traditional AI agent integrations often grant LLMs broad shell or SSH access, creating severe security vulnerabilities, privilege escalation vectors, and compliance violations. 

The **Model Context Protocol (MCP)** standardizes safe, sandboxed, schema-enforced communication between AI reasoning engines and production infrastructure. The agent interacts strictly through typed, read-only tools governed by JSON-RPC 2.0.

```
+-------------------+                    +-------------------------------+
|                   |   JSON-RPC 2.0     |   MCP Infrastructure Server   |
|   AI SRE Agent    | -----------------> |   (mcp_server/server.py)      |
|  (Reasoning Core) | <----------------- |                               |
+-------------------+     Tool Result    +-------------------------------+
                                                         |
                                        +----------------+----------------+
                                        |                |                |
                                        v                v                v
                                   [Kubernetes]    [Terraform]     [Azure KQL]
```

---

## 2. Supported Transports

The server implements both official MCP 2024 transport protocols:

### A. Standard I/O Transport (`stdio`)
- **Use Case**: Local CLI tools, Claude Desktop, Antigravity IDE, Cursor integration.
- **Protocol**: Newline-delimited JSON-RPC messages across standard input and output streams.
- **Execution**:
  ```bash
  python mcp_server/server.py
  ```

### B. Server-Sent Events Transport (`sse`)
- **Use Case**: Remote agent orchestration, microservices, and web consoles.
- **Endpoints**:
  - `GET /sse`: Establishes an HTTP SSE streaming session and returns the message dispatch URI (`event: endpoint\ndata: /message\n\n`).
  - `POST /message`: Accepts JSON-RPC requests from the client.
  - `GET /health`: Liveness probe endpoint returning HTTP 200.
- **Execution**:
  ```bash
  python mcp_server/sse_transport.py
  ```

---

## 3. Tool Catalog & Schema Definitions

### 1. `k8s_get_cluster_health`
- **Description**: Returns live node readiness states, CPU/memory pressure metrics, and cluster capacity.
- **Parameters**:
  - `namespace` *(string, optional, default: `"default"`)*: Target Kubernetes namespace.

### 2. `k8s_get_pod_anomalies`
- **Description**: Queries pods experiencing crash loops, memory exhaustion (OOMKilled exit code 137), or image pull failures.
- **Parameters**:
  - `namespace` *(string, optional, default: `"all"`)*: Filter pods by namespace or return cluster-wide anomalies.

### 3. `terraform_detect_state_drift`
- **Description**: Compares current live cloud resources against the Terraform `.tfstate` baseline and flags unauthorized manual overrides.
- **Parameters**:
  - `workspace` *(string, optional, default: `"prod"`)*: Targeted environment workspace.

### 4. `azure_query_telemetry`
- **Description**: Executes sandboxed read-only Kusto Query Language (KQL) queries against Azure Log Analytics.
- **Parameters**:
  - `query` *(string, required)*: The KQL query string.
  - `timespan` *(string, optional, default: `"PT1H"`)*: ISO 8601 evaluation window.

---

## 4. Error Code Standards

The server adheres to the JSON-RPC 2.0 standard error specification:

| Error Code | Constant | Meaning |
|:---:|:---|:---|
| `-32700` | `PARSE_ERROR` | Invalid JSON received by the server. |
| `-32600` | `INVALID_REQUEST` | The JSON sent is not a valid JSON-RPC 2.0 Request object. |
| `-32601` | `METHOD_NOT_FOUND` | The method does not exist or tool is unregistered. |
| `-32602` | `INVALID_PARAMS` | Invalid method parameter or missing required tool arguments. |
| `-32603` | `INTERNAL_ERROR` | Internal server exception during tool execution. |

---

## 5. Security Invariants & Zero-Trust Verification

1. **Destructive Statement Prevention**:
   The `KQLExecutor` scans queries for prohibited keywords (`drop`, `alter`, `delete`, `purge`) and immediately aborts execution.
2. **Credential Redaction**:
   All telemetry returned through MCP is sanitized via `gateway/llm_proxy.py` to mask connection strings, JWT tokens, and private IP addresses.
3. **Graceful Sandboxing**:
   In the absence of live cluster credentials, the server transitions automatically to high-fidelity deterministic simulation mode.
