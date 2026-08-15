"""
Shared, skip-friendly CSV export helper - same optional pattern for every
flow in this project that produces tabular output (Flows 3 & 4). Not used by
Flow 2, whose findings are grouped/nested per user story rather than flat
rows, per the project spec.
"""

import csv
from pathlib import Path
from typing import Dict, List

from config import settings
from ui.console_ui import confirm, print_success


def maybe_export(rows: List[Dict], default_filename: str) -> None:
    if not rows:
        return

    if not confirm("Export this to CSV?"):
        return

    out_dir = Path(settings.app.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / default_filename

    fieldnames = list(rows[0].keys())
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    print_success(f"Saved to {path}")