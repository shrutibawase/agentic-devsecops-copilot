# SRE Runbook: Azure Firewall TLS Inspection Failure & Certificate Expiry

## Metadata
- **ID:** RB-003
- **Category:** Networking / Security
- **Severity:** P1
- **Author:** Shruti Bawase

## Problem Statement
Outbound HTTPS connections from workload pods or VMs fail with SSL handshake timeouts, certificate validation errors, or 502 Bad Gateway at the egress perimeter.

## Root Cause Analysis
The intermediate CA certificate stored in Azure Key Vault used by Azure Firewall Premium for TLS inspection has expired, or the Key Vault managed identity has lost access rights.

## Triage & Investigation Steps
1. Query Azure Firewall application rule logs:
   ```kusto
   AzureDiagnostics
   | where Category == "AzureFirewallApplicationRule"
   | where msg_s has "SSL" or msg_s has "Certificate" or Action_s == "Deny"
   ```
2. Check certificate expiration status in Key Vault:
   ```bash
   az keyvault certificate show --vault-name "<VAULT_NAME>" --name "firewall-intermediate-ca"
   ```

## Remediation Runbook
1. Renew intermediate CA certificate in Key Vault.
2. Verify Key Vault access policy / RBAC role `Key Vault Certificate User` for Azure Firewall identity.
3. Resync firewall policy to refresh certificate cache.
