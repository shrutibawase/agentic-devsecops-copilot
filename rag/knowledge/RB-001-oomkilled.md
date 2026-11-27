# SRE Runbook: Kubernetes Pod OOMKilled (Exit Code 137)

## Metadata
- **ID:** RB-001
- **Category:** Kubernetes / Compute
- **Severity:** P1 / P2
- **Author:** Shruti Bawase

## Problem Statement
A container has terminated unexpectedly with exit code `137`. The Kubernetes pod status displays `OOMKilled` or `CrashLoopBackOff`.

## Root Cause Analysis
Exit code 137 indicates the container was terminated by the Linux kernel Out-Of-Memory (OOM) killer via `SIGKILL` because the process exceeded the container memory limit defined in the pod specification (`resources.limits.memory`).

## Triage & Investigation Steps
1. Identify the pod and namespace from alert:
   ```bash
   kubectl get pods -n <namespace> --field-selector status.phase!=Running
   ```
2. Describe pod events and container termination reason:
   ```bash
   kubectl describe pod <pod_name> -n <namespace> | grep -E "Exit Code|OOMKilled|Limits"
   ```
3. Query ContainerLog in Azure Log Analytics:
   ```kusto
   ContainerLog
   | where PodName == "<pod_name>"
   | where LogEntry has "OutOfMemoryError" or LogEntry has "Killed"
   ```

## Remediation Runbook
1. If temporary traffic surge: Increase memory requests and limits in Helm `values.yaml`:
   - `resources.requests.memory`: Set to 70% of peak memory.
   - `resources.limits.memory`: Increase by 100% (e.g. from `512Mi` to `1024Mi` or `2048Mi`).
2. If JVM application: Tune heap limits `-XX:MaxRAMPercentage=75.0` to prevent JVM heap from exceeding cgroup boundaries.
3. Apply Horizontal Pod Autoscaler (HPA) targeting 75% memory utilization.
