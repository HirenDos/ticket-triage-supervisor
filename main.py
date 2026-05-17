# Copyright (c) 2026 Hiren Doshi. All rights reserved.
# Licensed under the Proprietary Software License — see LICENSE file for terms.

"""
CLI entry point for the Support Ticket Triage Supervisor.

Commands:
  triage      — triage a single case from a JSON file
  demo        — triage all 5 sample cases in sequence
  show-report — display a previously generated triage report
  history     — list all past triage runs from outputs/

All console output uses rich for formatted display.
rich.Live is used for parallel agent progress during triage.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
import threading
from pathlib import Path
from datetime import datetime, timezone

from dotenv import load_dotenv
from rich import box
from rich.columns import Columns
from rich.console import Console
from rich.live import Live
from rich.markdown import Markdown
from rich.panel import Panel
from rich.progress import SpinnerColumn, TextColumn, Progress
from rich.table import Table
from rich.text import Text

load_dotenv()

console = Console()
logging.basicConfig(level=logging.WARNING)


# ---------------------------------------------------------------------------
# Priority → rich style mapping
# ---------------------------------------------------------------------------

_PRIORITY_STYLE: dict[str, tuple[str, str]] = {
    "P1": ("bold white on red",         "P1 — IMMEDIATE"),
    "P2": ("bold white on dark_orange",  "P2 — URGENT"),
    "P3": ("bold black on yellow",       "P3 — NORMAL"),
    "P4": ("bold white on green",        "P4 — LOW"),
}

_SEVERITY_STYLE: dict[str, str] = {
    "HIGH":   "bold red",
    "MEDIUM": "bold yellow",
    "LOW":    "bold green",
}


def _load_case(path: str):
    """
    Load and validate a SupportCase from a JSON file.

    Args:
        path: File path to the JSON case file.

    Returns:
        SupportCase Pydantic model instance.

    Raises:
        SystemExit: If the file does not exist or JSON is invalid.
    """
    from schemas.models import SupportCase

    case_path = Path(path)
    if not case_path.exists():
        console.print(f"[bold red]ERROR:[/bold red] File not found: {path}")
        sys.exit(1)

    try:
        data = json.loads(case_path.read_text(encoding="utf-8"))
        return SupportCase.model_validate(data)
    except Exception as exc:
        console.print(f"[bold red]ERROR:[/bold red] Failed to parse case file: {exc}")
        sys.exit(1)


def _print_case_panel(case) -> None:
    """
    Print a rich panel showing the loaded case metadata.

    Args:
        case: SupportCase instance to display.

    Returns:
        None.

    Raises:
        None.
    """
    table = Table(show_header=False, box=box.SIMPLE, padding=(0, 1))
    table.add_column("Field", style="bold cyan", width=18)
    table.add_column("Value", style="white")

    table.add_row("Case ID", case.case_id)
    table.add_row("Title", case.case_title)
    table.add_row("Reporter", case.reporter_role)
    table.add_row("Module", case.system_module or "N/A")
    table.add_row("Attachments", str(len(case.attachments)))
    table.add_row("Created", case.created_at)

    console.print(Panel(table, title="[bold blue]Case Loaded[/bold blue]", border_style="blue"))


def _print_routing_table(routing_decision) -> None:
    """
    Print a rich table showing the routing decision.

    Args:
        routing_decision: RoutingDecision Pydantic instance.

    Returns:
        None.

    Raises:
        None.
    """
    table = Table(title="Routing Decision", box=box.ROUNDED, border_style="cyan")
    table.add_column("Domain", style="bold cyan", width=16)
    table.add_column("Matched Keywords", style="white")
    table.add_column("Status", style="bold green")

    for domain in routing_decision.domains_selected:
        kws = routing_decision.matched_keywords.get(domain, [])
        kw_str = ", ".join(kws[:5]) if kws else "(semantic match)"
        table.add_row(domain, kw_str, "✅ Selected")

    console.print(table)
    fb_note = " [dim](fallback — all domains)[/dim]" if routing_decision.fallback_used else ""
    console.print(
        f"  Confidence: [bold]{routing_decision.routing_confidence:.0%}[/bold]{fb_note}\n"
        f"  Reason: {routing_decision.routing_reason}"
    )


def _run_triage_with_live(case) -> object:
    """
    Run the triage pipeline with a rich.Live parallel agent progress display.

    Shows a spinner per domain agent while they run in parallel. Each spinner
    is replaced with a checkmark when the agent completes.

    Args:
        case: SupportCase instance to triage.

    Returns:
        TriageReport Pydantic instance from the completed pipeline.

    Raises:
        SystemExit: If no ANTHROPIC_API_KEY is set.
        Exception: Propagates any pipeline errors after display cleanup.
    """
    import os
    if not os.environ.get("ANTHROPIC_API_KEY"):
        console.print("[bold red]ERROR:[/bold red] ANTHROPIC_API_KEY not set. Copy .env.example to .env and add your key.")
        sys.exit(1)

    from graph.pipeline import get_app_with_checkpointer
    from schemas.models import TriageState

    app = get_app_with_checkpointer()

    initial_state: dict = {
        "support_case": case,
        "routing_decision": None,
        "case_payloads": {},
        "findings": [],
        "audit_log": [],
        "triage_report": None,
        "processing_start_time": time.time(),
    }

    # We collect events from streaming to track agent completion
    agent_nodes = {
        "compliance_agent":    "Compliance",
        "voucher_agent":       "Voucher",
        "certification_agent": "Certification",
        "billing_agent":       "Billing",
        "data_agent":          "Data",
        "config_agent":        "Config",
    }

    agent_status: dict[str, str] = {k: "pending" for k in agent_nodes}
    routing_shown = False
    final_state = None

    progress = Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
        transient=True,
    )

    task_ids: dict[str, object] = {}
    for node_name, label in agent_nodes.items():
        tid = progress.add_task(f"[dim]{label} Agent — waiting[/dim]", total=None, visible=False)
        task_ids[node_name] = tid

    config = {"configurable": {"thread_id": case.case_id}}

    with Live(progress, console=console, refresh_per_second=10) as live:
        for event in app.stream(initial_state, config=config, stream_mode="updates"):
            for node_name, node_output in event.items():

                if node_name == "supervisor_route" and not routing_shown:
                    routing_decision = node_output.get("routing_decision")
                    if routing_decision:
                        live.stop()
                        _print_routing_table(routing_decision)
                        live.start()
                        for domain in routing_decision.domains_selected:
                            mapped = f"{domain}_agent"
                            if mapped in task_ids:
                                progress.update(
                                    task_ids[mapped],
                                    description=f"[yellow]{agent_nodes[mapped]} Agent — running…[/yellow]",
                                    visible=True,
                                )
                    routing_shown = True

                elif node_name in agent_nodes:
                    agent_status[node_name] = "done"
                    label = agent_nodes[node_name]
                    findings = node_output.get("findings", [])
                    sev = findings[0].severity.value if findings else "?"
                    conf = f"{findings[0].confidence:.0%}" if findings else "?"
                    progress.update(
                        task_ids[node_name],
                        description=f"[green]✅ {label} Agent — {sev} | {conf}[/green]",
                    )

                elif node_name == "supervisor_assemble":
                    final_state = node_output

    report = None
    if final_state and "triage_report" in final_state:
        report = final_state["triage_report"]
    elif final_state is None:
        # If streaming didn't capture the final node, run invoke to get the report
        result = app.invoke(initial_state, config=config)
        report = result.get("triage_report")

    return report


def _print_triage_report(report) -> None:
    """
    Print the completed TriageReport to the console using rich panels.

    Args:
        report: TriageReport Pydantic instance to display.

    Returns:
        None.

    Raises:
        None.
    """
    if report is None:
        console.print("[bold red]No triage report generated.[/bold red]")
        return

    priority_style, priority_label = _PRIORITY_STYLE.get(report.priority.value, ("bold white", report.priority.value))
    effort_str = report.effort_estimate.value
    agents_str = ", ".join(report.agents_invoked)

    # Header panel
    header_table = Table(show_header=False, box=box.SIMPLE, padding=(0, 1))
    header_table.add_column("", style="dim", width=22)
    header_table.add_column("")
    header_table.add_row("Priority", Text(priority_label, style=priority_style))
    header_table.add_row("Effort Estimate", effort_str)
    header_table.add_row("Agents Invoked", agents_str)
    header_table.add_row("Processing Time", f"{report.processing_time_seconds}s")
    header_table.add_row("Overall Confidence", f"{report.confidence:.0%}")
    console.print(Panel(header_table, title=f"[bold]Triage Report — {report.case_id}[/bold]", border_style=priority_style.split()[-1] if "on " in priority_style else "white"))

    # Root cause
    console.print(Panel(
        report.root_cause_summary,
        title="[bold cyan]Root Cause Analysis[/bold cyan]",
        border_style="cyan",
    ))

    # Findings
    for finding in report.findings:
        sev_style = _SEVERITY_STYLE.get(finding.severity.value, "white")
        sev_badge = Text(f" {finding.severity.value} ", style=f"bold white on {'red' if finding.severity.value == 'HIGH' else 'yellow' if finding.severity.value == 'MEDIUM' else 'green'}")
        finding_table = Table(show_header=False, box=box.SIMPLE, padding=(0, 1))
        finding_table.add_column("", style="dim", width=20)
        finding_table.add_column("")
        finding_table.add_row("Root Cause", finding.root_cause)
        finding_table.add_row("Impact", finding.impact)
        finding_table.add_row("Confidence", f"{finding.confidence:.0%}")
        fix_steps_str = "\n".join(f"{i}. {s}" for i, s in enumerate(finding.fix_steps, 1))
        finding_table.add_row("Fix Steps", fix_steps_str)
        console.print(Panel(
            finding_table,
            title=f"[bold]{finding.domain.upper()} Finding[/bold]  {sev_badge}",
            border_style="red" if finding.severity.value == "HIGH" else "yellow" if finding.severity.value == "MEDIUM" else "green",
        ))

    # Fix recommendations
    rec_table = Table(title="Fix Recommendations", box=box.ROUNDED, border_style="cyan")
    rec_table.add_column("#", width=4, style="dim")
    rec_table.add_column("Title", style="bold")
    rec_table.add_column("Owner", style="cyan", width=14)
    rec_table.add_column("Priority", width=10)
    rec_table.add_column("Steps")

    for i, rec in enumerate(report.fix_recommendations, 1):
        sev_style = _SEVERITY_STYLE.get(rec.priority.value, "white")
        steps_str = "\n".join(f"• {s}" for s in rec.steps)
        rec_table.add_row(str(i), rec.title, rec.owner_hint, Text(rec.priority.value, style=sev_style), steps_str)
    console.print(rec_table)

    # Impact analysis
    impact = report.impact_analysis
    impact_table = Table(title="Impact Analysis", box=box.ROUNDED, border_style="yellow")
    impact_table.add_column("Area", style="bold cyan", width=24)
    impact_table.add_column("Detail")
    impact_table.add_row("Affected Modules", ", ".join(impact.affected_modules))
    impact_table.add_row("Tenants Affected", str(impact.estimated_tenants_affected) if impact.estimated_tenants_affected is not None else "Unknown")
    impact_table.add_row(
        "Regulatory Risk",
        f"[bold red]YES[/bold red] — {impact.regulatory_risk_description}" if impact.regulatory_risk else "[green]No[/green]",
    )
    impact_table.add_row(
        "Financial Impact",
        f"[bold orange3]YES[/bold orange3] — {impact.financial_impact_description}" if impact.financial_impact else "[green]No[/green]",
    )
    console.print(impact_table)

    # Test guidance
    test_table = Table(title="Test Guidance", box=box.ROUNDED, border_style="green")
    test_table.add_column("Title", style="bold", width=28)
    test_table.add_column("Precondition", width=30)
    test_table.add_column("Steps")
    test_table.add_column("Expected Result", width=30)
    for tc in report.test_guidance:
        steps_str = "\n".join(f"{i}. {s}" for i, s in enumerate(tc.steps, 1))
        test_table.add_row(tc.title, tc.precondition, steps_str, tc.expected_result)
    console.print(test_table)

    # Escalation flags
    if report.escalation_flags:
        esc_lines = []
        for ef in report.escalation_flags:
            esc_lines.append(f"[bold]{ef.urgency.value}[/bold]: {ef.reason}")
            esc_lines.append(f"  → {ef.suggested_escalation_path}")
        console.print(Panel(
            "\n".join(esc_lines),
            title="[bold red]⚠️  Escalation Flags — Human Review Required[/bold red]",
            border_style="red",
        ))

    # Output paths
    outputs_dir = Path("outputs")
    json_path = outputs_dir / f"{report.case_id}_triage.json"
    md_path = outputs_dir / f"{report.case_id}_triage.md"
    console.print(Panel(
        f"[green]✅ JSON:[/green] {json_path}\n[green]✅ Markdown:[/green] {md_path}",
        title="[bold]Report Saved[/bold]",
        border_style="green",
    ))


def cmd_triage(args) -> None:
    """
    Execute the triage command: load a case file and run the full pipeline.

    Args:
        args: Parsed argparse namespace with .input and .verbose attributes.

    Returns:
        None.

    Raises:
        SystemExit: On invalid input or missing API key.
    """
    case = _load_case(args.input)
    _print_case_panel(case)

    console.print("\n[bold cyan]Starting triage pipeline...[/bold cyan]\n")
    report = _run_triage_with_live(case)

    if args.verbose and report:
        console.print("\n[dim]Audit log:[/dim]")
        for entry in report.audit_log:
            console.print(f"  [dim]{entry}[/dim]")

    _print_triage_report(report)


def cmd_demo(args) -> None:
    """
    Run triage on all 5 sample cases in sequence.

    Args:
        args: Parsed argparse namespace (unused, present for consistency).

    Returns:
        None.

    Raises:
        None.
    """
    sample_dir = Path("sample_cases")
    case_files = sorted(sample_dir.glob("*.json"))

    if not case_files:
        console.print("[bold red]No sample cases found in sample_cases/[/bold red]")
        sys.exit(1)

    console.print(Panel(
        f"Running demo triage on {len(case_files)} sample cases",
        title="[bold blue]Demo Mode[/bold blue]",
        border_style="blue",
    ))

    for i, case_file in enumerate(case_files, 1):
        console.rule(f"[bold]Case {i}/{len(case_files)}: {case_file.name}[/bold]")
        case = _load_case(str(case_file))
        _print_case_panel(case)
        report = _run_triage_with_live(case)
        _print_triage_report(report)
        console.print()

    console.print(Panel(
        f"[bold green]Demo complete.[/bold green] {len(case_files)} cases triaged.\n"
        f"Reports saved to [cyan]outputs/[/cyan]",
        title="Demo Summary",
        border_style="green",
    ))


def cmd_show_report(args) -> None:
    """
    Display a previously generated triage report from outputs/.

    Args:
        args: Parsed argparse namespace with .case_id attribute.

    Returns:
        None.

    Raises:
        SystemExit: If the report file does not exist.
    """
    outputs_dir = Path("outputs")
    json_path = outputs_dir / f"{args.case_id}_triage.json"
    md_path = outputs_dir / f"{args.case_id}_triage.md"

    if json_path.exists():
        console.print(f"\n[bold]Loading report from:[/bold] {json_path}\n")
        from schemas.models import TriageReport
        data = json.loads(json_path.read_text(encoding="utf-8"))
        try:
            report = TriageReport.model_validate(data)
            _print_triage_report(report)
        except Exception as exc:
            console.print(f"[yellow]Note: Could not parse as TriageReport model ({exc}). Showing raw JSON.[/yellow]")
            console.print_json(json_path.read_text(encoding="utf-8"))
    elif md_path.exists():
        console.print(f"\n[bold]Showing Markdown report:[/bold] {md_path}\n")
        console.print(Markdown(md_path.read_text(encoding="utf-8")))
    else:
        console.print(f"[bold red]No report found for case ID:[/bold red] {args.case_id}")
        console.print(f"Expected: {json_path} or {md_path}")
        sys.exit(1)


def cmd_history(args) -> None:
    """
    List all past triage runs from the outputs/ directory.

    Args:
        args: Parsed argparse namespace (unused).

    Returns:
        None.

    Raises:
        None.
    """
    outputs_dir = Path("outputs")
    json_files = sorted(outputs_dir.glob("*_triage.json"))

    if not json_files:
        console.print("[dim]No triage reports found in outputs/[/dim]")
        return

    table = Table(title="Triage History", box=box.ROUNDED, border_style="cyan")
    table.add_column("Case ID", style="bold cyan", width=20)
    table.add_column("Priority", width=10)
    table.add_column("Effort", width=8)
    table.add_column("Domains", width=40)
    table.add_column("Time (s)", width=10)
    table.add_column("File", style="dim")

    for jf in json_files:
        try:
            data = json.loads(jf.read_text(encoding="utf-8"))
            case_id = data.get("case_id", jf.stem.replace("_triage", ""))
            priority = data.get("priority", "?")
            effort = data.get("effort_estimate", "?")
            domains = ", ".join(data.get("domains_investigated", []))
            proc_time = str(data.get("processing_time_seconds", "?"))
            priority_style, _ = _PRIORITY_STYLE.get(priority, ("white", priority))
            table.add_row(case_id, Text(priority, style=priority_style), effort, domains, proc_time, jf.name)
        except Exception:
            table.add_row(jf.stem, "?", "?", "?", "?", jf.name)

    console.print(table)
    console.print(f"\n[dim]{len(json_files)} report(s) found in {outputs_dir}/[/dim]")


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------

def main() -> None:
    """
    Parse CLI arguments and dispatch to the appropriate command function.

    Args:
        None.

    Returns:
        None.

    Raises:
        SystemExit: On invalid arguments or command errors.
    """
    parser = argparse.ArgumentParser(
        prog="python main.py",
        description="Support Ticket Triage Supervisor — Multi-Agent Pipeline",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python main.py triage --input sample_cases/case_compliance_error.json
  python main.py triage --input sample_cases/case_multi_domain.json --verbose
  python main.py demo
  python main.py show-report --case-id CASE-2026-001
  python main.py history
        """,
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    # triage command
    triage_parser = subparsers.add_parser("triage", help="Triage a single case from a JSON file")
    triage_parser.add_argument("--input", "-i", required=True, help="Path to case JSON file")
    triage_parser.add_argument("--verbose", "-v", action="store_true", help="Show full audit log after report")

    # demo command
    subparsers.add_parser("demo", help="Triage all 5 sample cases in sequence")

    # show-report command
    show_parser = subparsers.add_parser("show-report", help="Display a previously generated triage report")
    show_parser.add_argument("--case-id", required=True, help="Case ID (e.g. CASE-2026-001)")

    # history command
    subparsers.add_parser("history", help="List all past triage runs")

    args = parser.parse_args()

    dispatch = {
        "triage": cmd_triage,
        "demo": cmd_demo,
        "show-report": cmd_show_report,
        "history": cmd_history,
    }

    handler = dispatch.get(args.command)
    if handler:
        handler(args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
