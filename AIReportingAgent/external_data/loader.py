"""
Loads the data that has NO Azure DevOps equivalent - Tosca test execution
artefacts (JUnit XML, detailed per-test results, run trend), the environment
readiness log, and the SLA/data-quality rulebook. None of these are ADO work
items, so unlike bugs/test cases/requirements (fetched live via
agents/ado_actions_agent.py) they're read from disk here.

Directory is settings.app.external_data_dir (default external_data/input/).
"""
from __future__ import annotations

import csv
import xml.etree.ElementTree as ET
from datetime import datetime, date
from pathlib import Path
from typing import Optional

try:
    import openpyxl
except ImportError:  # pragma: no cover
    openpyxl = None

from config import settings

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / settings.app.external_data_dir

FILES = {
    "detailed_results": "Detailed_execution_results.csv",
    "env_log": "Environment_Status_Log.csv",
    "run_trend": "Run_trend.csv",
    "junit_xml": "JUnit_XML.xml",
    "sla_definitions": "ADO_SLA_Definitions.xlsx",
}


def data_path(key: str) -> Path:
    return DATA_DIR / FILES[key]


def require_file(key: str) -> Path:
    p = data_path(key)
    if not p.exists():
        raise FileNotFoundError(
            f"Expected external data file '{FILES[key]}' was not found in {DATA_DIR}.\n"
            f"See README.md -> 'External data reference' for the expected format."
        )
    return p


def read_csv(key: str) -> list[dict]:
    p = require_file(key)
    with open(p, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def parse_date(value: Optional[str]):
    """Best-effort parse of the date formats used across ADO fields and Tosca exports."""
    if not value:
        return None
    value = value.strip()
    for fmt in ("%Y-%m-%dT%H:%M:%S.%fZ", "%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%d %H:%M:%S",
                "%Y-%m-%d %H:%M", "%Y-%m-%d", "%m/%d/%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            continue
    return None


def business_days_between(start: datetime, end: datetime) -> int:
    if not start or not end:
        return 0
    if end < start:
        start, end = end, start
    days = 0
    cur = start.date()
    end_d = end.date()
    while cur < end_d:
        cur = date.fromordinal(cur.toordinal() + 1)
        if cur.weekday() < 5:  # Mon-Fri
            days += 1
    return days


def load_sla_rules() -> dict:
    """Load ADO_SLA_Definitions.xlsx (SLA_Thresholds / DataQuality_Rules /
    Routing_Guide sheets) into plain dict/list structures. Falls back to
    built-in defaults if the workbook or openpyxl is unavailable."""
    defaults = {
        "resolution_sla_days": {"1 - Critical": 1, "2 - High": 3, "3 - Medium": 7, "4 - Low": 14},
        "triage_sla_days": 1,
        "reopen_rate_alert_pct": 20,
        "daily_execution_completion_pct": 95,
        "pass_rate_drop_alert_pp": 10,
        "pass_rate_floor_pct": 80,
        "blocker_age_alert_days": 2,
        "blocker_count_alert": 3,
        "env_max_downtime_min": 30,
    }
    p = data_path("sla_definitions")
    if not p.exists() or openpyxl is None:
        return defaults
    try:
        wb = openpyxl.load_workbook(p, data_only=True)
        ws = wb["SLA_Thresholds"]
        rules = dict(defaults)
        res = {}
        for row in ws.iter_rows(min_row=3, values_only=True):
            if not row or not row[0]:
                continue
            category, metric, scope, threshold, unit, _notes = (list(row) + [None] * 6)[:6]
            if metric == "Resolution SLA" and scope:
                try:
                    res[scope] = int(threshold)
                except (TypeError, ValueError):
                    pass
            elif metric == "Triage SLA (New -> Active)" and threshold:
                rules["triage_sla_days"] = int(threshold)
            elif metric == "Reopen rate alert" and threshold:
                rules["reopen_rate_alert_pct"] = float(threshold)
            elif metric == "Daily execution completion" and threshold:
                rules["daily_execution_completion_pct"] = float(threshold)
            elif metric == "Pass-rate drop alert" and threshold:
                rules["pass_rate_drop_alert_pp"] = float(threshold)
            elif metric == "Pass-rate floor" and threshold:
                rules["pass_rate_floor_pct"] = float(threshold)
            elif metric == "Blocker age alert" and threshold:
                rules["blocker_age_alert_days"] = int(threshold)
            elif metric == "Blocker count alert" and threshold:
                rules["blocker_count_alert"] = int(threshold)
            elif metric == "Max downtime tolerated" and threshold:
                rules["env_max_downtime_min"] = float(threshold)
        if res:
            rules["resolution_sla_days"] = res
        return rules
    except Exception:
        return defaults


def load_dq_rules() -> list[dict]:
    """Load the DataQuality_Rules sheet (R1-R10 catalogue) for display/reference."""
    p = data_path("sla_definitions")
    if not p.exists() or openpyxl is None:
        return []
    wb = openpyxl.load_workbook(p, data_only=True)
    ws = wb["DataQuality_Rules"]
    rules = []
    for row in ws.iter_rows(min_row=4, values_only=True):
        if not row or not row[0]:
            continue
        rule_id, name, applies_to, check, severity, fix = (list(row) + [None] * 6)[:6]
        rules.append({"id": rule_id, "name": name, "applies_to": applies_to,
                       "check": check, "severity": severity, "fix": fix})
    return rules


def parse_junit_xml() -> list[dict]:
    """Flatten the JUnit XML into one dict per <testcase>, including any <failure>."""
    p = require_file("junit_xml")
    tree = ET.parse(p)
    root = tree.getroot()
    out = []
    for suite in root.findall("testsuite"):
        props = {pr.get("name"): pr.get("value") for pr in suite.findall("./properties/property")}
        for tc in suite.findall("testcase"):
            failure = tc.find("failure")
            sysout = tc.find("system-out")
            entry = {
                "suite": suite.get("name"),
                "run_id": props.get("run.id"),
                "build": props.get("sap.build"),
                "system": props.get("sap.system"),
                "classname": tc.get("classname"),
                "name": tc.get("name"),
                "time": tc.get("time"),
                "status": "Failed" if failure is not None else "Passed",
                "failure_message": failure.get("message") if failure is not None else None,
                "failure_type": failure.get("type") if failure is not None else None,
                "failure_detail": (failure.text or "").strip() if failure is not None else None,
                "system_out": (sysout.text or "").strip() if sysout is not None else None,
            }
            out.append(entry)
    return out


def ensure_output_dir() -> Path:
    out = ROOT / settings.app.output_dir
    out.mkdir(parents=True, exist_ok=True)
    return out


def write_report(filename: str, content: str) -> Path:
    out = ensure_output_dir()
    p = out / filename
    p.write_text(content, encoding="utf-8")
    return p
