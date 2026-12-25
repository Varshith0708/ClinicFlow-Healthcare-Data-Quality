import csv
import os
from pathlib import Path
import tempfile
import unittest

from audit_appointments import (
    REQUIRED_COLUMNS, audit, read_appointments, run_audit, valid_date, validate_row,
)


def make_row(**changes):
    row = dict(zip(REQUIRED_COLUMNS, (
        "A001", "PT001", "Dr. Mira Vale", "2026-01-05", "Scheduled", "Cardiology",
    )))
    row.update(changes)
    return row


class AuditTests(unittest.TestCase):
    def test_exact_comparison_includes_whitespace_and_extra_columns(self):
        first = {**make_row(), "note": "one"}
        second = {**first, "note": "two"}
        third = {**first, "patient_id": " PT001"}
        cleaned, _, counts = audit([first, second, third, first.copy()], [*REQUIRED_COLUMNS, "note"])
        self.assertEqual(cleaned, [first, second, third])
        self.assertEqual(counts["duplicates"], 1)

    def test_short_rows_and_source_numbers(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "input.csv"
            path.write_text(
                ",".join(REQUIRED_COLUMNS) + '\n\n'
                'A001,PT001,"Dr.\nVale",2026-01-05,Scheduled\n'
                'A001,PT001,"Dr.\nVale",2026-01-05,Scheduled,\n'
                'A001,PT001,"Dr.\nVale",2026-01-05,Scheduled\n', encoding="utf-8"
            )
            columns, rows = read_appointments(path)
            cleaned, flagged, counts = audit(rows, columns)
            self.assertEqual((counts["original"], counts["duplicates"], counts["remaining"]), (3, 1, 2))
            self.assertEqual(len(cleaned), 2)
            self.assertEqual([row["source_row"] for row in flagged], [3, 4])
            self.assertTrue(all(row["issue_details"] == "Missing department" for row in flagged))

    def test_overlapping_issues_count_records_once_per_category(self):
        bad = make_row(patient_id="", doctor_name="", appointment_date="2026-02-30", appointment_status="Pending")
        _, flagged, counts = audit([bad, bad.copy(), make_row()], REQUIRED_COLUMNS)
        self.assertEqual((counts["original"], counts["duplicates"], counts["remaining"]), (3, 1, 2))
        self.assertEqual((counts["missing"], counts["invalid_dates"], counts["invalid_statuses"], counts["flagged"]), (1, 1, 1, 1))
        self.assertEqual(flagged[0]["source_row"], 2)
        self.assertEqual(len(flagged[0]["issue_details"].split("; ")), 4)

    def test_malformed_headers_and_extra_fields_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "input.csv"
            for content in ("appointment_id\nA001\n", ",".join(REQUIRED_COLUMNS) + ",patient_id\n",
                            ",".join(REQUIRED_COLUMNS) + "\n1,2,3,4,5,6,7\n"):
                with self.subTest(content=content):
                    path.write_text(content, encoding="utf-8")
                    with self.assertRaises(ValueError):
                        read_appointments(path)

    def test_output_hard_link_cannot_overwrite_input(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "input.csv"
            path.write_text(",".join(REQUIRED_COLUMNS) + "\n", encoding="utf-8")
            try:
                os.link(path, root / "appointments_cleaned.csv")
            except OSError as error:
                self.skipTest(f"Hard links unavailable: {error}")
            original = path.read_bytes()
            with self.assertRaises(ValueError):
                run_audit(path, root)
            self.assertEqual(path.read_bytes(), original)

    def test_exact_duplicates_and_counts(self):
        first = make_row()
        second = make_row(appointment_id="A002")
        cleaned, flagged, counts = audit([first, first.copy(), second], REQUIRED_COLUMNS)
        self.assertEqual(cleaned, [first, second])
        self.assertEqual((counts["original"], counts["duplicates"], counts["remaining"]), (3, 1, 2))
        self.assertEqual(flagged, [])

    def test_missing_values(self):
        issues, missing, invalid_date, invalid_status = validate_row(
            make_row(patient_id=" ", doctor_name="", appointment_date="")
        )
        self.assertTrue(missing)
        self.assertFalse(invalid_date)
        self.assertFalse(invalid_status)
        self.assertEqual(len(issues), 3)

    def test_invalid_dates(self):
        for value in ("2026-02-30", "2026-13-01", "01/05/2026"):
            with self.subTest(value=value):
                self.assertTrue(validate_row(make_row(appointment_date=value))[2])
        self.assertTrue(valid_date("2024-02-29"))
        self.assertFalse(valid_date("2025-02-29"))

    def test_invalid_statuses(self):
        self.assertTrue(validate_row(make_row(appointment_status="Pending"))[3])
        for status in ("Scheduled", "Completed", "Cancelled", "No-show"):
            with self.subTest(status=status):
                self.assertFalse(validate_row(make_row(appointment_status=status))[3])

    def test_empty_csv(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "empty.csv"
            path.write_text("", encoding="utf-8")
            columns, rows = read_appointments(path)
            self.assertEqual(rows, [])
            cleaned, flagged, counts = audit(rows, columns)
            self.assertEqual((cleaned, flagged, counts["remaining"]), ([], [], 0))
            report = run_audit(path, Path(directory) / "output")
            self.assertIn("Original rows: 0", report)

    def test_invalid_records_are_preserved_in_outputs(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "input.csv"
            bad = make_row(patient_id="", appointment_date="2026-02-30", appointment_status="Pending")
            with path.open("w", encoding="utf-8", newline="") as source:
                writer = csv.DictWriter(source, fieldnames=REQUIRED_COLUMNS)
                writer.writeheader()
                writer.writerows([bad, bad, make_row(appointment_id="A002")])
            original = path.read_bytes()
            run_audit(path, root / "output")
            self.assertEqual(path.read_bytes(), original)
            with (root / "output" / "appointments_cleaned.csv").open(encoding="utf-8", newline="") as source:
                cleaned = list(csv.DictReader(source))
            with (root / "output" / "appointments_issues.csv").open(encoding="utf-8", newline="") as source:
                flagged = list(csv.DictReader(source))
            self.assertEqual(len(cleaned), 2)
            self.assertEqual(cleaned[0], bad)
            self.assertEqual(len(flagged), 1)
            self.assertEqual(flagged[0]["source_row"], "2")
            self.assertIn("Invalid appointment_date", flagged[0]["issue_details"])

    def test_output_cannot_overwrite_input(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "appointments_cleaned.csv"
            path.write_text(",".join(REQUIRED_COLUMNS) + "\n", encoding="utf-8")
            original = path.read_bytes()
            with self.assertRaises(ValueError):
                run_audit(path, Path(directory))
            self.assertEqual(path.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
