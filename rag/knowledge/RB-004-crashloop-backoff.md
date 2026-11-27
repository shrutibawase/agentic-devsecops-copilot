# SRE Runbook: Kubernetes Pod CrashLoopBackOff & Readiness Failure

## Metadata
- **ID:** RB-004
- **Category:** Kubernetes / Workloads
- **Severity:** P2
- **Author:** Shruti Bawase

## Problem Statement
A deployment pod continuously restarts, cycling through `CrashLoopBackOff` state. Readiness and liveness probes are returning HTTP 500 or timeout.

## Root Cause Analysis
Application startup exception, missing environment variable, database connection timeout, or failed configuration volume mount.

## Triage & Investigation Steps
1. Fetch previous container crash logs:
   ```bash
   kubectl logs <pod_name> -n <namespace> --previous --tail=100
   ```
2. Check readiness probe failure events:
   ```bash
   kubectl describe pod <pod_name> -n <namespace> | grep -A 5 "Events:"
   ```

## Remediation Runbook
1. If secret/configmap missing: verify secret provider class and Vault agent sidecar synchronization.
2. If initial startup time exceeds probe threshold: increase `initialDelaySeconds` in pod readiness probe.
3. If database unreachable: verify network security group and private DNS resolution.
