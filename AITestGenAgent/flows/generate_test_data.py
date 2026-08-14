import csv
import json
from pathlib import Path

from agents.test_data_agent import generate_test_data
from config import settings
from models.test_data import SCHEMA_SAMPLE, build_record_model, build_records_list_model, parse_schema
from ui.console_ui import ask, console, print_error, print_header, print_info, print_success, print_warning, spinner


async def run() -> None:
    print_header("Generate Test Data")
    console.print(SCHEMA_SAMPLE)

    fields = None
    while fields is None:
        schema_str = ask("Schema [required]")
        try:
            fields = parse_schema(schema_str)
        except ValueError as exc:
            print_error(f"Invalid schema: {exc}")

    record_count = None
    while record_count is None:
        count_str = ask("Number of records [required]")
        if count_str.isdigit() and int(count_str) > 0:
            record_count = int(count_str)
        else:
            print_error("Please enter a positive whole number.")

    record_model = build_record_model(fields)
    records_list_model = build_records_list_model(record_model)

    with spinner("Generating test data..."):
        try:
            result = await generate_test_data(fields, record_count, records_list_model)
        except Exception as exc:  # noqa: BLE001
            print_error(f"Failed to generate test data: {exc}")
            return

    records = result.records
    print_info(f"Generated {len(records)} record(s). Preview (first 5):")
    for r in records[:5]:
        console.print(f"  {r.model_dump()}")

    fmt = ""
    while fmt not in ("csv", "json", "skip"):
        fmt = ask("Save as 'csv', 'json', or 'skip' to discard").lower()

    if fmt == "skip":
        print_warning("Not saved.")
        return

    output_dir = Path(settings.app.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    filename_base = ask("Output filename (without extension)") or "test_data"
    output_path = output_dir / f"{filename_base}.{fmt}"

    if fmt == "json":
        with open(output_path, "w") as f:
            json.dump([r.model_dump(mode="json") for r in records], f, indent=2, default=str)
    else:
        field_names = [name for name, _ in fields]
        with open(output_path, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=field_names)
            writer.writeheader()
            for r in records:
                writer.writerow(r.model_dump(mode="json"))

    print_success(f"Saved to {output_path}")
