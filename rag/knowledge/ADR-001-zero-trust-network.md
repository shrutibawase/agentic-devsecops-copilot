# Architecture Decision Record: Zero-Trust Transit Networking & Private Endpoints

## Metadata
- **ID:** ADR-001
- **Status:** Accepted
- **Context:** Enterprise Cloud Security Architecture
- **Author:** Shruti Bawase

## Context & Problem Statement
Direct internet exposure of compute workloads and PaaS endpoints introduces lateral movement risk and violates CIS Microsoft Azure Foundations Benchmark §6.1.

## Decision
All workload spokes must route internet-bound egress through the central Azure Firewall (`0.0.0.0/0` UDR next-hop). All PaaS services (Key Vault, Storage Accounts, SQL Databases) must be accessed strictly via Private Endpoints on dedicated subnets with private DNS zones. Public network access on all PaaS services must be set to `Disabled`.

## Consequences
- **Positive:** Perimeter attack surface reduced to zero; compliance with NIST SP 800-207 Zero Trust Architecture.
- **Operational:** Administrative access requires Azure Bastion; all outbound API egress requires explicit Azure Firewall application rules.
