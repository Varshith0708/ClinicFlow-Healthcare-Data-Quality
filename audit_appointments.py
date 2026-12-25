import argparse
import csv
from datetime import date
from pathlib import Path
import re
import sys


REQUIRED_COLUMNS = (
    "appointment_id", "patient_id", "doctor_name", "appointment_date",
    "appointment_status", "department",
)
VALID_STATUSES = {"Scheduled", "Completed", "Cancelled", "No-show"}


class AppointmentRow(dict):
    """A row with its original CSV record number and field count."""

    def __init__(self, values, source_row, field_count):
        super().__init__(values)
        self.source_row = source_row
        self.field_count = field_count


def read_appointments(path):
    """Read strings without changing their contents. An empty file has no rows."""
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.reader(source, strict=True)
        columns = next(reader, None)
        if columns is None:
            return list(REQUIRED_COLUMNS), []
        if len(set(columns)) != len(columns):
            raise ValueError("CSV contains duplicate column names.")
        missing = set(REQUIRED_COLUMNS) - set(columns)
        if missing:
            raise ValueError(f"Missing required columns: {', '.join(sorted(missing))}")
        if {"source_row", "issue_details"} & set(columns):
            raise ValueError("CSV uses reserved columns source_row or issue_details.")
        rows = []
        for source_row, values in enumerate(reader, start=2):
            if not values:
                continue  # Ignore empty lines while keeping subsequent source numbers accurate.
            if len(values) > len(columns):
                raise ValueError(f"Extra fields near CSV line {reader.line_num}.")
            # Pad short rows for validation while retaining their original field count.
            padded = values + [""] * (len(columns) - len(values))
            rows.append(AppointmentRow(zip(columns, padded), source_row, len(values)))
    return columns, rows


def remove_duplicates(rows, columns):
    """Keep the first occurrence and its logical CSV row number (header is 1)."""
    seen = set()
    unique = []
    duplicates = 0
    for row_number, row in enumerate(rows, start=2):
        field_count = getattr(row, "field_count", len(columns))
        key = (field_count, tuple(row[column] for column in columns))
        if key in seen:
            duplicates += 1
        else:
            seen.add(key)
            unique.append((getattr(row, "source_row", row_number), row))
    return unique, duplicates


def valid_date(value):
    """Accept only real calendar dates written as YYYY-MM-DD."""
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return False
    try:
        date.fromisoformat(value)
        return True
    except ValueError:
        return False


def validate_row(row):
    """Return issue messages and per-record flags; blanks are missing values."""
    missing = [column for column in REQUIRED_COLUMNS if not row[column].strip()]
    issues = [f"Missing {column}" for column in missing]
    date_value = row["appointment_date"].strip()
    status = row["appointment_status"].strip()
    invalid_date = bool(date_value) and not valid_date(date_value)
    invalid_status = bool(status) and status not in VALID_STATUSES
    if invalid_date:
        issues.append("Invalid appointment_date")
    if invalid_status:
        issues.append("Invalid appointment_status")
    return issues, bool(missing), invalid_date, invalid_status


def audit(rows, columns):
    unique, duplicates = remove_duplicates(rows, columns)
    counts = {
        "original": len(rows), "duplicates": duplicates, "remaining": len(unique),
        "missing": 0, "invalid_dates": 0, "invalid_statuses": 0,
    }
    flagged = []
    for row_number, row in unique:
        issues, missing, invalid_date, invalid_status = validate_row(row)
        counts["missing"] += missing
        counts["invalid_dates"] += invalid_date
        counts["invalid_statuses"] += invalid_status
        if issues:
            flagged.append({**row, "source_row": row_number, "issue_details": "; ".join(issues)})
    counts["flagged"] = len(flagged)
    return [row for _, row in unique], flagged, counts


def format_report(counts):
    return "\n".join([
        "ClinicFlow Appointment Data Quality Report",
        "==========================================",
        f"Original rows: {counts['original']}",
        f"Exact duplicate rows removed: {counts['duplicates']}",
        f"Rows after duplicate removal: {counts['remaining']}",
        "",
        "Validation results (after duplicate removal)",
        f"Records with missing values: {counts['missing']}",
        f"Records with invalid dates: {counts['invalid_dates']}",
        f"Records with invalid statuses: {counts['invalid_statuses']}",
        f"Records with any validation issue: {counts['flagged']}",
        "",
        "Summary",
        f"{counts['remaining'] - counts['flagged']} of {counts['remaining']} retained records pass validation.",
        "Records with validation issues remain in the cleaned CSV for review.",
        "Issue categories can overlap. Duplicate removals are counted separately.",
        "",
    ])


def write_csv(path, columns, rows):
    with path.open("w", encoding="utf-8", newline="") as target:
        writer = csv.DictWriter(target, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def run_audit(input_path, output_dir):
    columns, rows = read_appointments(input_path)
    cleaned, flagged, counts = audit(rows, columns)
    outputs = [output_dir / name for name in (
        "appointments_cleaned.csv", "appointments_issues.csv", "quality_report.txt"
    )]
    for index, path in enumerate(outputs):
        for other in [input_path, *outputs[:index]]:
            if path.resolve() == other.resolve() or (
                path.exists() and other.exists() and path.samefile(other)
            ):
                raise ValueError("Input and output files must be distinct.")
    output_dir.mkdir(parents=True, exist_ok=True)
    write_csv(outputs[0], columns, cleaned)
    write_csv(outputs[1], columns + ["source_row", "issue_details"], flagged)
    report = format_report(counts)
    outputs[2].write_text(report, encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description="Audit appointment CSV data.")
    parser.add_argument("input", nargs="?", type=Path, default=Path("appointments.csv"))
    parser.add_argument("--output-dir", type=Path, default=Path("output"))
    args = parser.parse_args()
    try:
        print(run_audit(args.input, args.output_dir), end="")
    except (OSError, ValueError, csv.Error) as error:
        print(f"Audit failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
