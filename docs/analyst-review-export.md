# Analyst review results CSV export

## Purpose

The Streamlit **Network Incident Review** page includes **Download analyst review results (CSV)** after an analysis is loaded. This is an optional, presentation-layer export of the current saved analysis. It does **not** change model inference, incident priorities, database state, or the API contract.

## Workflow

1. Generate the demo data, launch FastAPI and Streamlit as documented in `README.md`.
2. Upload `var/synthetic_splunk_format.csv` and select **Analyze CSV**.
3. Inspect a flow, choose `reviewed` or `dismissed`, and select **Save review**.
4. Select **Download analyst review results (CSV)**. The output includes every result in the analysis, not only rows matching the on-screen priority filter.
5. Open the downloaded CSV to verify the saved review status, score, priority, reasons, and associated event/source/asset IDs.

## Design boundary

- **Source of truth:** FastAPI and SQLite; the UI only exports the `StoredAnalysis` returned by the API.
- **Transform:** `capstone/review_export.py` serializes results deterministically as UTF-8 CSV.
- **Output:** `analysis_<analysis_id>_reviews.csv`; no server-side file is written.
- **Privacy:** The CSV contains source/asset identifiers, event timestamps and analyst review status. Treat it as security data and do not commit operational exports to GitHub.
- **Limitations:** Scores describe relative unusualness, **not** confirmed attacks. The export is not the nine-column Splunk flow import format and should not be uploaded into the existing model input directly.

## Verification

Run `.venv/bin/python -m unittest discover -s tests -p 'test_review_export.py' -v` and the full test suite. Verify manually that saving a review, reopening the analysis, and downloading the CSV show the same review state.
