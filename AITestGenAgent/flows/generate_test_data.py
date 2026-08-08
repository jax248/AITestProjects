import csv
import json
from pathlib import Path

from agents.test_data_agent import generate_test_data
from config import settings
from models.test_data import SCHEMA_SAMPLE, build_record_model, build_records_list_model, parse_schema


async def run() -> None:
    print("\n=== Generate Test Data ===")
    print(SCHEMA_SAMPLE)

    fields = None
    while fields is None:
        schema_str = input("\nSchema [required]: ").strip()
        try:
            fields = parse_schema(schema_str)
        except ValueError as exc:
            print(f"Invalid schema: {exc}")

    record_count = None
    while record_count is None:
        count_str = input("Number of records [required]: ").strip()
        if count_str.isdigit() and int(count_str) > 0:
            record_count = int(count_str)
        else:
            print("Please enter a positive whole number.")

    record_model = build_record_model(fields)
    records_list_model = build_records_list_model(record_model)

    print("\nGenerating test data... this may take a moment.")
    try:
        result = await generate_test_data(fields, record_count, records_list_model)
    except Exception as exc:  # noqa: BLE001
        print(f"Failed to generate test data: {exc}")
        return

    records = result.records
    print(f"\nGenerated {len(records)} record(s). Preview (first 5):")
    for r in records[:5]:
        print(f"  {r.model_dump()}")

    fmt = ""
    while fmt not in ("csv", "json", "skip"):
        fmt = input("\nSave as 'csv', 'json', or 'skip' to discard: ").strip().lower()

    if fmt == "skip":
        print("Not saved.")
        return

    output_dir = Path(settings.app.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    filename_base = input("Output filename (without extension): ").strip() or "test_data"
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

    print(f"Saved to {output_path}")