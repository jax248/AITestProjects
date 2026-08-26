"""
Flow 5 - Daily SLA-Breach Monitoring & Alerting.

Also deterministic end-to-end, same reasoning as flows/ado_data_validation.py -
"has this metric crossed a threshold" is a fixed rule, not a judgment call, so
no LLM is used here. See ado_agent_baseline_context.md's core architectural
principle.

Data: bugs are fetched live from ADO. Environment_Status_Log.csv and
Run_trend.csv are read from disk because they are external operational
artefacts, not ADO work items. SLA thresholds and category names come from
external_data/input/ADO_SLA_Definitions.xlsx.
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
        last_action = _parse_ado_date(b.changed_date) or _parse_ado_date(b.created_date)
        if not last_action:
            continue
        age = loader.business_days_between(last_action, now)
        severity = (b.severity or "").strip()
        threshold = next((value for scope, value in sla_days.items()
                  if str(scope).strip().lower() == severity.lower()), None)
        if threshold is not None and age > threshold:
            alerts.append({
                "category": "Defect Ageing",
                "type": "No-action SLA breach",
                "item": b.id,
                "detail": f"{severity or 'Unspecified'} defect has had no update for {age} business days "
                          f"(SLA {threshold}; last update {b.changed_date or b.created_date})",
                "owner": b.assigned_to or "Unassigned",
            })
    return alerts


def defect_triage_alerts(bugs, rules):
    alerts = []
    now = datetime.now()
    threshold = rules["triage_sla_days"]
    for bug in bugs:
        if bug.state != "New":
            continue
        created = _parse_ado_date(bug.created_date)
        if not created:
            continue
        age = loader.business_days_between(created, now)
        if age > threshold:
            alerts.append({
                "category": "Defect Ageing",
                "type": "Triage SLA breach",
                "item": bug.id,
                "detail": f"New bug is awaiting triage for {age} business days (SLA {threshold})",
                "owner": bug.assigned_to or "Unassigned",
            })
    return alerts


def _parse_ado_date(value):
    if not value:
        return None
    parsed = loader.parse_date(value)
    if parsed:
        return parsed
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).replace(tzinfo=None)
    except (TypeError, ValueError):
        return None


def execution_progress_alerts(trend, rules):
    alerts = []
    if not trend:
        return alerts
    latest = trend[-1]
    pass_rate = float(latest.get("pass_rate_pct", 0))
    if pass_rate < rules["pass_rate_floor_pct"]:
        alerts.append({"category": "Execution Progress", "type": "Pass-rate floor breach", "item": latest["run_id"],
                        "detail": f"Pass rate {pass_rate}% below floor {rules['pass_rate_floor_pct']}%",
                        "owner": "QE Lead"})
    if len(trend) >= 2:
        prev = float(trend[-2]["pass_rate_pct"])
        drop = prev - pass_rate
        if drop >= rules["pass_rate_drop_alert_pp"]:
            alerts.append({"category": "Execution Progress", "type": "Pass-rate drop alert", "item": latest["run_id"],
                            "detail": f"Pass rate dropped {drop:.1f} points vs previous run ({prev}% -> {pass_rate}%)",
                            "owner": "QE Lead"})
    total = int(latest.get("total", 0) or 0)
    not_executed = int(latest.get("not_executed", 0) or 0)
    executed = total - not_executed
    completion_pct = 100 * executed / total if total else 0
    if completion_pct < rules["daily_execution_completion_pct"]:
        alerts.append({"category": "Execution Progress", "type": "Execution completion breach", "item": latest["run_id"],
                        "detail": f"Only {completion_pct:.1f}% of planned cases executed "
                                  f"(target {rules['daily_execution_completion_pct']}%)",
                        "owner": "Automation Lead"})
    return alerts


def blocker_alerts(trend, rules):
    if not trend:
        return []
    latest = trend[-1]
    blocked = int(latest.get("blocked", 0) or 0)
    if blocked <= rules["blocker_count_alert"]:
        return []
    return [{
        "category": "Blockers",
        "type": "Blocked test alert",
        "item": latest.get("run_id", "n/a"),
        "detail": f"{blocked} tests are blocked (alert threshold {rules['blocker_count_alert']})",
        "owner": "QE Lead",
    }]


def environment_alerts(env_log, rules):
    alerts = []
    for row in env_log:
        downtime = float(row.get("Downtime_Min") or 0)
        if downtime > rules["env_max_downtime_min"]:
            alerts.append({
                "category": "Environment Readiness",
                "type": "Environment readiness breach",
                "item": f"{row.get('Environment')} {row.get('Date')}",
                "detail": f"Downtime {downtime:.0f} min exceeds max {rules['env_max_downtime_min']:.0f} min "
                          f"({row.get('Reason') or 'no reason given'})",
                "owner": "Basis/Env Team",
            })
    return alerts


def _print_alerts(alerts):
    if not alerts:
        print_info("No SLA breaches detected.")
        return
    categories = ["Defect Ageing", "Execution Progress", "Blockers", "Environment Readiness"]
    for category in categories:
        category_alerts = [alert for alert in alerts if alert.get("category") == category]
        if not category_alerts:
            continue
        console.rule(f"[bold red]{category}[/bold red]", style="red")
        table = Table(box=box.SIMPLE_HEAVY, border_style="red", header_style="bold red", show_lines=True)
        table.add_column("Alert type")
        table.add_column("Item")
        table.add_column("Detail")
        table.add_column("Notify")
        for alert in category_alerts:
            table.add_row(alert["type"], alert["item"], alert["detail"], alert["owner"])
        console.print(table)


def _report_markdown(alerts) -> str:
    lines = ["# Daily SLA-Breach Monitoring & Alerts", "",
             f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}",
             f"Total alerts: {len(alerts)}", ""]
    if not alerts:
        lines.append("_No SLA breaches detected._")
    else:
        for category in ["Defect Ageing", "Execution Progress", "Blockers", "Environment Readiness"]:
            category_alerts = [alert for alert in alerts if alert.get("category") == category]
            if not category_alerts:
                continue
            lines += [f"## {category}", "", "| Alert type | Item | Detail | Notify |", "|---|---|---|---|"]
            lines.extend(f"| {alert['type']} | {alert['item']} | {alert['detail']} | {alert['owner']} |"
                         for alert in category_alerts)
            lines.append("")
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
    alerts += defect_triage_alerts(bug_list.bugs, rules)
    alerts += execution_progress_alerts(trend, rules)
    alerts += blocker_alerts(trend, rules)
    alerts += environment_alerts(env_log, rules)

    _print_alerts(alerts)

    if confirm("Save this report to output/05_sla_breach_alerts.md?"):
        path = loader.write_report("05_sla_breach_alerts.md", _report_markdown(alerts))
        console.print(f"[dim]Saved to {path}[/dim]")