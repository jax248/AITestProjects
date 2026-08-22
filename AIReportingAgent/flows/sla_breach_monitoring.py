"""
Flow 5 - Daily SLA-Breach Monitoring & Alerting.

Also deterministic end-to-end, same reasoning as flows/ado_data_validation.py -
"has this metric crossed a threshold" is a fixed rule, not a judgment call, so
no LLM is used here. See ado_agent_baseline_context.md's core architectural
principle.

Data: bugs fetched live from ADO (defect ageing uses System.CreatedDate/
System.ChangedDate/State - directly available fields, no need for revision
history for this threshold check). Environment_Status_Log.csv and
Run_trend.csv are read from disk - neither has an ADO equivalent (they're
not work items). SLA thresholds come from external_data/input/ADO_SLA_Definitions.xlsx.
"""
from datetime import datetime

from rich.table import Table
from rich import box

from agents import ado_actions_agent
from external_data import loader
from ui.console_ui import console, print_header, print_error, print_info, spinner, confirm

OPEN_STATES = {"New", "Active"}


def defect_ageing_alerts(bugs, rules):
    alerts = []
    now = datetime.now()
    sla_days = rules["resolution_sla_days"]
    for b in bugs:
        if b.state not in OPEN_STATES:
            continue
        created = loader.parse_date(b.created_date)
        if not created:
            continue
        age = loader.business_days_between(created, now)
        threshold = sla_days.get(b.severity or "", None)
        if threshold is not None and age > threshold:
            alerts.append({
                "type": "Defect ageing SLA breach",
                "item": b.id,
                "detail": f"{b.severity} bug open {age} business days (SLA {threshold})",
                "owner": b.assigned_to or "Unassigned",
            })
    return alerts


def execution_progress_alerts(trend, rules):
    alerts = []
    if not trend:
        return alerts
    latest = trend[-1]
    pass_rate = float(latest.get("pass_rate_pct", 0))
    if pass_rate < rules["pass_rate_floor_pct"]:
        alerts.append({"type": "Pass-rate floor breach", "item": latest["run_id"],
                        "detail": f"Pass rate {pass_rate}% below floor {rules['pass_rate_floor_pct']}%",
                        "owner": "QE Lead"})
    if len(trend) >= 2:
        prev = float(trend[-2]["pass_rate_pct"])
        drop = prev - pass_rate
        if drop >= rules["pass_rate_drop_alert_pp"]:
            alerts.append({"type": "Pass-rate drop alert", "item": latest["run_id"],
                            "detail": f"Pass rate dropped {drop:.1f} points vs previous run ({prev}% -> {pass_rate}%)",
                            "owner": "QE Lead"})
    total = int(latest.get("total", 0) or 0)
    not_executed = int(latest.get("not_executed", 0) or 0)
    executed = total - not_executed
    completion_pct = 100 * executed / total if total else 0
    if completion_pct < rules["daily_execution_completion_pct"]:
        alerts.append({"type": "Execution completion breach", "item": latest["run_id"],
                        "detail": f"Only {completion_pct:.1f}% of planned cases executed "
                                  f"(target {rules['daily_execution_completion_pct']}%)",
                        "owner": "Automation Lead"})
    return alerts


def environment_alerts(env_log, rules):
    alerts = []
    for row in env_log:
        downtime = float(row.get("Downtime_Min") or 0)
        if downtime > rules["env_max_downtime_min"]:
            alerts.append({
                "type": "Environment readiness breach",
                "item": f"{row.get('Environment')} {row.get('Date')}",
                "detail": f"Downtime {downtime:.0f} min exceeds max {rules['env_max_downtime_min']:.0f} min "
                          f"({row.get('Reason') or 'no reason given'})",
                "owner": "Basis/Env Team",
            })
    return alerts


def _print_alerts(alerts):
    console.print(f"Total alerts: {len(alerts)}\n")
    if not alerts:
        print_info("No SLA breaches detected.")
        return
    table = Table(title="SLA breach alerts", box=box.SIMPLE_HEAVY, border_style="red", header_style="bold red", show_lines=True)
    table.add_column("Alert type")
    table.add_column("Item")
    table.add_column("Detail")
    table.add_column("Notify")
    for a in alerts:
        table.add_row(a["type"], a["item"], a["detail"], a["owner"])
    console.print(table)


def _report_markdown(alerts) -> str:
    lines = ["# Daily SLA-Breach Monitoring & Alerts", "",
             f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}",
             f"Total alerts: {len(alerts)}", ""]
    if not alerts:
        lines.append("_No SLA breaches detected._")
    else:
        lines += ["| Alert type | Item | Detail | Notify |", "|---|---|---|---|"]
        for a in alerts:
            lines.append(f"| {a['type']} | {a['item']} | {a['detail']} | {a['owner']} |")
    return "\n".join(lines)


async def run(project: str) -> None:
    print_header("Daily SLA-Breach Monitoring & Alerting")
    try:
        with spinner("Fetching bugs from Azure DevOps..."):
            bug_list = await ado_actions_agent.list_bugs(project)
        trend = loader.read_csv("run_trend")
        env_log = loader.read_csv("env_log")
        rules = loader.load_sla_rules()
    except FileNotFoundError as exc:
        print_error(str(exc))
        return
    except Exception as exc:  # noqa: BLE001
        print_error(f"Could not fetch bugs from ADO: {exc}")
        return

    alerts = []
    alerts += defect_ageing_alerts(bug_list.bugs, rules)
    alerts += execution_progress_alerts(trend, rules)
    alerts += environment_alerts(env_log, rules)

    _print_alerts(alerts)

    if confirm("Save this report to output/05_sla_breach_alerts.md?"):
        path = loader.write_report("05_sla_breach_alerts.md", _report_markdown(alerts))
        console.print(f"[dim]Saved to {path}[/dim]")