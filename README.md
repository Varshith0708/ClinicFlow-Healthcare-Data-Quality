# ClinicFlow – Healthcare Appointment Data Quality Auditor

Clinic administrators need reliable appointment data for reporting. Duplicate records can inflate totals, while missing fields and invalid dates or statuses can make reports misleading. ClinicFlow identifies these problems using a synthetic CSV example. All patient IDs and doctor names in the sample are fictional.

## Features

- Counts input records and removes exact duplicates, keeping the first occurrence.
- Checks all six required fields for blanks, validates calendar dates in `YYYY-MM-DD` format, and checks statuses against Scheduled, Completed, Cancelled and No-show.
- Preserves the input and retains every nonduplicate record in the cleaned CSV, including records with issues.
- Writes a separate issues CSV and a readable report. Validation counts are calculated after deduplication, and a record can appear in more than one issue category.

## Project structure

```text
appointments.csv              Synthetic input data
audit_appointments.py         Auditor and command-line interface
test_audit_appointments.py    unittest test suite
README.md                    Project documentation
output/                      Generated files after running the auditor
  appointments_cleaned.csv   All unique records, including invalid records
  appointments_issues.csv    Flagged records with source_row and issue_details
  quality_report.txt         Counts and summary
```

## Install and run

Install Python 3.10 or newer, then open a terminal in this folder. The project uses only the Python standard library, so no packages need to be installed.

```powershell
python --version
python audit_appointments.py
```

On Windows, `py` can be used instead of `python` if the Python launcher is installed. To audit another file or choose an output folder, run the following command.

```powershell
python audit_appointments.py my_appointments.csv --output-dir my_output
```

The input must contain the six named columns shown in the sample. Additional columns are retained and included in exact duplicate comparisons. Parsed field values and the number of fields are compared exactly for duplicates. Short rows are padded with blanks in the outputs and flagged for missing required fields. Validation ignores surrounding whitespace, treats blank fields as missing, and treats nonblank unrecognized statuses or invalid dates as separate errors. Status spelling and capitalization must match the allowed values. The `source_row` in the issues file is the logical CSV record number, with the header counted as row 1. Empty lines are skipped as data but counted in source numbering. Quoted multiline fields can span multiple physical lines.

An empty file produces an empty audit. A nonempty file with missing required headers or extra fields in a row is rejected. Existing files in the output folder with the generated names are overwritten on each run. The input CSV is never overwritten.

## Expected output

The sample contains 24 rows, including 2 exact duplicates. The report should show 22 retained rows, 4 records with missing values, 2 with invalid dates, 2 with invalid statuses and 8 with any validation issue. The remaining 14 records pass validation. Review the issues CSV before using the data for reporting.

## Testing

Run the complete test suite from the project folder.

```powershell
python -m unittest discover -v
```

The tests cover duplicates, missing values, invalid dates and statuses, row counts, empty input, preservation of invalid records and input overwrite protection.
