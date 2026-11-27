# SRE Runbook: Terraform Out-of-Band State Drift Remediation

## Metadata
- **ID:** RB-002
- **Category:** Terraform / Governance
- **Severity:** P2 / P3
- **Author:** Shruti Bawase

## Problem Statement
Automated nightly drift detection or MCP server reports state divergence between version-controlled Terraform code and live Azure resources.

## Root Cause Analysis
Manual interventions in Azure Portal, emergency hotfixes, or untracked automated scripts modified security rules, route tables, or firewall policies without corresponding Git pull requests.

## Triage & Investigation Steps
1. Execute targeted plan to inspect drift delta:
   ```bash
   terraform plan -detailed-exitcode -no-color -var-file="environments/prod/terraform.tfvars"
   ```
2. Inspect audit logs for manual change actor:
   ```kusto
   AzureActivity
   | where OperationNameValue has "write" or OperationNameValue has "securityRules"
   | where ActivityStatusValue == "Success"
   | project TimeGenerated, Caller, Resource, OperationNameValue
   ```

## Remediation Runbook
1. If modification is unauthorized (e.g. open SSH port 22):
   - Overwrite out-of-band changes immediately:
     ```bash
     terraform apply -auto-approve -var-file="environments/prod/terraform.tfvars"
     ```
2. If modification was an approved emergency change:
   - Backport live resource attributes into the corresponding module `main.tf`.
   - Open GitOps pull request for peer review and automated pipeline apply.
