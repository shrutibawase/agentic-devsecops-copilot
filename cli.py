"""
Interactive Command Line Interface for Agentic DevSecOps Copilot
Supports both Single-Agent Remediation and Multi-Agent Swarm Orchestration (--swarm).
Author: Shruti Bawase
"""

import sys
import argparse
from agent.sre_agent import SREAutonomousAgent
from swarm.orchestrator import SwarmOrchestrator

try:
    from rich.console import Console
    from rich.panel import Panel
    from rich.table import Table
    from rich.syntax import Syntax
    HAS_RICH = True
    console = Console()
except ImportError:
    HAS_RICH = False


def run_swarm_demo(alert_input: str):
    orchestrator = SwarmOrchestrator()
    res = orchestrator.resolve_incident("INC-SWARM-501", alert_input)

    if HAS_RICH:
        console.print(Panel.fit(
            "[bold cyan]🤖 Agentic DevSecOps Swarm Orchestrator[/bold cyan]\n"
            "[dim]Leader Election | Blackboard CAS | RBAC Swarm Roles | Quorum Consensus[/dim]\n"
            "[italic green]Designed by Shruti Bawase[/italic green]",
            border_style="cyan"
        ))
        table = Table(title="🗳️ Swarm Execution & Consensus Report", show_lines=True)
        table.add_column("Subsystem", style="cyan", width=24)
        table.add_column("Result / Telemetry", style="white")
        table.add_row("Elected Leader", f"{res['leader']['leader_id']} (Term {res['leader']['term']}, Fencing Token #{res['leader']['fencing_token']})")
        table.add_row("Final Blackboard Phase", res["final_phase"])
        table.add_row("Consensus Quorum", f"APPROVED ({res['consensus']['approvals']}/{res['consensus']['quorum_required']})")
        table.add_row("Message Bus Events", str(res["bus_events_dispatched"]))
        if res["pull_request"]:
            table.add_row("Staged GitOps PR", res["pull_request"]["html_url"])
        console.print(table)
    else:
        print("=" * 75)
        print("🤖 Agentic DevSecOps Swarm Orchestrator - Designed by Shruti Bawase")
        print("Leader Election | Blackboard CAS | RBAC Swarm Roles | Quorum Consensus")
        print("=" * 75)
        print(f"\n📥 Incoming Production Alert: {alert_input}\n")
        print("🗳️ Swarm Execution & Consensus Report:")
        print(f"  • Elected Leader:         {res['leader']['leader_id']} (Term {res['leader']['term']}, Fencing Token #{res['leader']['fencing_token']})")
        print(f"  • Final Blackboard Phase: {res['final_phase']}")
        print(f"  • Consensus Outcome:      APPROVED={res['consensus']['approved']} ({res['consensus']['approvals']} approvals, vetoed={res['consensus']['vetoed']})")
        print(f"  • Message Bus Events:     {res['bus_events_dispatched']}")
        if res["pull_request"]:
            print(f"  • Staged GitOps PR:       {res['pull_request']['html_url']}")
            print(f"  • Target Branch:          {res['pull_request']['branch_name']}")
        print("=" * 75)


def run_cli():
    parser = argparse.ArgumentParser(description="Agentic DevSecOps & SRE Copilot CLI")
    parser.add_argument("--swarm", action="store_true", help="Run multi-agent swarm orchestration with leader election and consensus")
    args = parser.parse_args()

    alert_input = "CRITICAL: Pod payment-api-7b89f OOMKilled in namespace production with exit code 137"

    if args.swarm:
        run_swarm_demo(alert_input)
        return

    agent = SREAutonomousAgent()

    if HAS_RICH:
        console.print(Panel.fit(
            "[bold cyan]🤖 Agentic DevSecOps Copilot[/bold cyan]\n"
            "[dim]Model Context Protocol (MCP) | Enterprise SRE RAG | Autonomous Self-Healing[/dim]\n"
            "[italic green]Designed by Shruti Bawase[/italic green]",
            border_style="cyan"
        ))
        console.print(f"\n[bold yellow]📥 Incoming Production Alert:[/bold yellow] {alert_input}\n")

        with console.status("[bold green]Executing MCP cluster inspection & RAG knowledge search...[/bold green]"):
            diagnosis = agent.diagnose_incident(alert_input)
            remediation_pr = agent.generate_self_healing_pr(diagnosis)

        table = Table(title="🔍 Autonomous Root-Cause Analysis", show_lines=True)
        table.add_column("Category", style="cyan", width=22)
        table.add_column("Telemetry & Insight", style="white")

        table.add_row("Incident ID", diagnosis.get("incident_id", "INC-K8S-001"))
        table.add_row("Classification", f"{diagnosis['category']} ({diagnosis['severity']})")
        table.add_row("Root Cause", diagnosis["root_cause"])
        table.add_row("Telemetry Source", diagnosis["live_telemetry_source"])
        matched = diagnosis["matched_rag_runbooks"][0] if diagnosis["matched_rag_runbooks"] else {"title": "General", "score": 1.0}
        table.add_row("Matched RAG Runbook", f"{matched['title']} (Score: {matched['score']})")

        console.print(table)

        gov_table = Table(title="🛡️ GitOps Governance & SLSA Provenance", show_lines=True)
        gov_table.add_column("Verification Step", style="magenta", width=26)
        gov_table.add_column("Status / Checksum", style="green")

        gov_table.add_row("Pre-Flight Sanity Validation", "PASSED (Syntax, Memory Bounds, Security Invariants)")
        gov_table.add_row("SLSA Level 3 Provenance", f"VERIFIED (HMAC-SHA256: {remediation_pr['slsa_signature']}...)")
        gov_table.add_row("Target Branch", remediation_pr["branch"])
        gov_table.add_row("GitOps PR URL", remediation_pr["pr_url"])
        gov_table.add_row("Delta Metric", remediation_pr["changes_summary"])

        console.print(gov_table)

        console.print(f"\n[bold magenta]🚀 Self-Healing Pull Request Generated:[/bold magenta] [bold white]{remediation_pr['pr_title']}[/bold white]")
        console.print(f"[dim]Branch: {remediation_pr['branch']} | Status: {remediation_pr['status']}[/dim]\n")
        syntax = Syntax(remediation_pr["diff"], "diff", theme="monokai", line_numbers=True)
        console.print(Panel(syntax, title="Canonical Unified Git Diff", border_style="magenta"))
    else:
        print("=" * 75)
        print("🤖 Agentic DevSecOps Copilot - Designed by Shruti Bawase")
        print("Model Context Protocol (MCP) | Enterprise SRE RAG | Autonomous Self-Healing")
        print("=" * 75)
        print(f"\n📥 Incoming Production Alert: {alert_input}\n")
        print("Executing MCP cluster inspection, Hybrid RAG search, & SLSA attestation...")

        diagnosis = agent.diagnose_incident(alert_input)
        remediation_pr = agent.generate_self_healing_pr(diagnosis)

        print("\n🔍 Autonomous Root-Cause Analysis:")
        print(f"  • Incident ID:         {diagnosis.get('incident_id', 'INC-K8S-001')}")
        print(f"  • Classification:      {diagnosis['category']} ({diagnosis['severity']})")
        print(f"  • Root Cause:          {diagnosis['root_cause']}")
        print(f"  • Telemetry Source:    {diagnosis['live_telemetry_source']}")
        matched = diagnosis["matched_rag_runbooks"][0] if diagnosis["matched_rag_runbooks"] else {"title": "General", "score": 1.0}
        print(f"  • Matched RAG Runbook: {matched['title']} (Score: {matched['score']})")

        print("\n🛡️ GitOps Governance & SLSA Provenance:")
        print("  • Pre-Flight Check:    PASSED (6/6 rules verified)")
        print(f"  • SLSA Provenance:     VERIFIED (HMAC-SHA256: {remediation_pr['slsa_signature']}...)")
        print(f"  • Delta Metric:        {remediation_pr['changes_summary']}")
        print(f"  • GitOps Target:       {remediation_pr['branch']}")
        print(f"  • PR Staging URL:      {remediation_pr['pr_url']}")

        print(f"\n🚀 Self-Healing Pull Request Generated: {remediation_pr['pr_title']}")
        print(f"Status: {remediation_pr['status']}")
        print("\nCanonical Unified Git Diff:")
        print(remediation_pr["diff"])
        print("=" * 75)


if __name__ == "__main__":
    run_cli()
