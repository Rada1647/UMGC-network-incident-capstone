"""Regression checks for the analyst review CSV export."""

import csv
import io
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from capstone.analysis import analyze_batch
from capstone.contracts import AnalyzeRequest, SCHEMA_VERSION
from capstone.csv_adapter import parse_export
from capstone.demo import DEMO_ASSETS, build_demo
from capstone.model import load_bundle
from capstone.review_export import EXPORT_FIELDS, export_review_csv
from capstone.storage import Repository


class ReviewExportTests(unittest.TestCase):
    def test_export_includes_all_events_and_saved_review_states(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            source = build_demo(root)
            records = parse_export(source.read_bytes()).records
            model = load_bundle(root / "model")
            repository = Repository(root / "analyses.sqlite3")
            repository.initialize()
            response = analyze_batch(
                AnalyzeRequest(schema_version=SCHEMA_VERSION, records=records),
                model, DEMO_ASSETS, repository, perf_counter(),
            )
            selected_id = response.results[0].event_id
            repository.set_review(response.analysis_id, selected_id, "reviewed")
            stored = repository.get_analysis(response.analysis_id)

            raw = export_review_csv(stored)
            rows = list(csv.DictReader(io.StringIO(raw.decode("utf-8"))))
            self.assertEqual(tuple(rows[0]), EXPORT_FIELDS)
            self.assertEqual(len(rows), 30)
            self.assertEqual({row["event_id"] for row in rows}, {r.event_id for r in records})
            edited = next(row for row in rows if row["event_id"] == selected_id)
            self.assertEqual(edited["review_status"], "reviewed")
            self.assertTrue(edited["review_updated_at"])
            self.assertEqual(edited["source_id"], records[0].source_id)
            self.assertTrue(all(row["analysis_id"] == response.analysis_id for row in rows))
            self.assertTrue(all(row["priority"] in {"high", "medium", "low"} for row in rows))

    def test_export_does_not_change_saved_analysis(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            source = build_demo(root)
            records = parse_export(source.read_bytes()).records
            repository = Repository(root / "analyses.sqlite3")
            repository.initialize()
            response = analyze_batch(
                AnalyzeRequest(schema_version=SCHEMA_VERSION, records=records),
                load_bundle(root / "model"), DEMO_ASSETS, repository, perf_counter(),
            )
            before = repository.get_analysis(response.analysis_id)
            self.assertEqual(export_review_csv(before), export_review_csv(before))
            self.assertEqual(repository.get_analysis(response.analysis_id), before)


if __name__ == "__main__":
    unittest.main()
