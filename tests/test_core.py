import csv
import io
import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

import numpy as np
from pydantic import ValidationError

from capstone.analysis import analyze_batch, rank_events
from capstone.contracts import (
    CSV_FIELDS, MAX_BYTES, MAX_RECORDS, SCHEMA_VERSION, AnalyzeRequest, Event, ReviewRequest, parse_payload,
)
from capstone.csv_adapter import parse_export
from capstone.demo import DEMO_ASSETS, build_demo, synthetic_records
from capstone.model import load_bundle, prepare_features, select_threshold
from capstone.storage import NotFoundError, Repository, StorageError


def export(records, fields=CSV_FIELDS) -> bytes:
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=fields)
    writer.writeheader()
    writer.writerows(records)
    return stream.getvalue().encode()


class ContractTests(unittest.TestCase):
    def setUp(self):
        self.record = synthetic_records(1, seed=4, day=7)[0].model_dump()

    def test_valid_csv_and_duplicates(self):
        result = parse_export(b"\xef\xbb\xbf" + export([self.record, self.record]))
        self.assertEqual(result.errors, [])
        self.assertEqual(result.duplicates_removed, 1)
        self.assertEqual([event.model_dump() for event in result.records], [self.record])

    def test_csv_rejects_conflicting_duplicate_and_bad_header(self):
        conflict = dict(self.record, bwd_bytes=0)
        result = parse_export(export([self.record, conflict]))
        self.assertEqual(result.records, [])
        self.assertIn("conflicting", result.errors[0].issues[0])
        self.assertTrue(parse_export(export([self.record], CSV_FIELDS[::-1])).errors)

    def test_csv_rejects_invalid_rows_and_sizes(self):
        for raw in (b"\xff", b"x" * (MAX_BYTES + 1), export([]), export([dict(self.record, fwd_packets="1.2")]),
                    export([self.record]) + b'"unterminated'):
            with self.subTest(size=len(raw), prefix=raw[:20]):
                imported = parse_export(raw)
                self.assertTrue(imported.errors)
                self.assertEqual(imported.records, [])

    def test_csv_and_json_enforce_record_limits(self):
        events = synthetic_records(MAX_RECORDS + 1, seed=6, day=7)
        payloads = [event.model_dump() for event in events]
        self.assertEqual(len(parse_export(export(payloads[:MAX_RECORDS])).records), MAX_RECORDS)
        self.assertTrue(parse_export(export(payloads)).errors)
        self.assertEqual(len(AnalyzeRequest(schema_version=SCHEMA_VERSION, records=events[:MAX_RECORDS]).records),
                         MAX_RECORDS)
        for invalid in ([], events, [events[0], events[0]]):
            with self.assertRaises(ValidationError):
                AnalyzeRequest(schema_version=SCHEMA_VERSION, records=invalid)

    def test_json_types_and_calendar_time(self):
        for changes in (
            {"fwd_packets": "1"}, {"fwd_packets": True}, {"fwd_packets": 1.0}, {"fwd_packets": -1},
            {"fwd_packets": 1_000_000_001}, {"bwd_bytes": None}, {"unexpected": "value"},
            {"event_time": "2017-02-31T00:00:00Z"}, {"event_time": "2017-07-07T00:00:00+00:00"},
            {"event_id": "A" * 64},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValidationError):
                Event.model_validate(dict(self.record, **changes))
        self.assertEqual(Event.model_validate(dict(self.record, duration_us=10**12)).duration_us, 10**12)

    def test_json_rejects_duplicate_keys_and_nonstandard_constants(self):
        for raw in (b'{"review_status":"reviewed","review_status":"dismissed"}', b'{"review_status":NaN}', b"{"):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                parse_payload(raw, ReviewRequest)
        self.assertEqual(parse_payload(b'{"review_status":"reviewed"}', ReviewRequest).review_status, "reviewed")


class AnalysisTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = cls.enterClassContext(TemporaryDirectory())
        cls.directory = Path(directory)
        demo_csv = build_demo(cls.directory)
        cls.records = parse_export(demo_csv.read_bytes()).records
        cls.bundle = load_bundle(cls.directory / "model")

    def setUp(self):
        temp = Path(self.enterContext(TemporaryDirectory()))
        self.repository = Repository(temp / "analyses.sqlite3")
        self.repository.initialize()
        self.request = AnalyzeRequest(schema_version=SCHEMA_VERSION, records=self.records)

    def test_features_and_threshold_selection(self):
        features = prepare_features(self.records)
        self.assertEqual(features.shape, (30, 5))
        self.assertEqual(features.dtype, np.float32)
        np.testing.assert_allclose(features[0], np.log1p([900, 8_000, 4_000, 7_000_000, 3_000_000]))
        scores = np.asarray([.95, .90, .90, .80, .70] + [.10] * 8)
        labels = [False, True, True, False, True] + [False] * 8
        self.assertEqual(select_threshold(scores, labels), .90)
        self.assertGreater(select_threshold(np.asarray([.9, .5]), [False, True]), .9)

    def test_repeat_window_includes_exact_boundary_and_same_time(self):
        times = ("2017-07-07T00:05:00.1Z", "2017-07-07T00:00:00.0999999Z",
                 "2017-07-07T00:00:00.100Z", "2017-07-07T00:05:00.1000000Z")
        records = [
            Event.model_validate(dict(record.model_dump(), event_time=time, asset_id="unknown", source_id="host_007"))
            for record, time in zip(self.records[:4], times, strict=True)
        ]
        results, warnings = rank_events(records, [.6, .8, .9, .7], .6, DEMO_ASSETS)
        self.assertEqual([result.event_id for result in results], [record.event_id for record in records])
        self.assertEqual([result.repeat_count for result in results], [3, 1, 2, 3])
        self.assertEqual([result.priority for result in results], ["high", "medium", "medium", "high"])
        self.assertEqual(results[0].reasons, ["ANOMALY_THRESHOLD", "REPEATED_ACTIVITY"])
        self.assertEqual([warning.code for warning in warnings], ["UNKNOWN_ASSET_DEFAULTED"] * 4)

    def test_synthetic_flow_scoring_and_review_survive_reopening(self):
        response = analyze_batch(self.request, self.bundle, DEMO_ASSETS, self.repository, perf_counter())
        self.assertEqual(response.record_count, 30)
        self.assertEqual([item.priority for item in response.results[:6]],
                         ["medium", "medium", "high", "high", "medium", "low"])
        self.assertIn("CRITICAL_ASSET", response.results[3].reasons)
        self.assertTrue(all(item.review_status == "unreviewed" for item in response.results))

        event_id = response.results[2].event_id
        review = self.repository.set_review(response.analysis_id, event_id, "reviewed")
        self.assertIsNotNone(review.review_updated_at)
        reopened = Repository(self.repository.path)
        stored = reopened.get_analysis(response.analysis_id)
        self.assertEqual(stored.records, self.records)
        expected = response.results[2].model_copy(update={
            "review_status": "reviewed", "review_updated_at": review.review_updated_at,
        })
        self.assertEqual(stored.results[2], expected)
        self.assertEqual(stored.results[:2] + stored.results[3:], response.results[:2] + response.results[3:])
        self.assertEqual(reopened.set_review(response.analysis_id, event_id, "reviewed"), review)
        self.assertEqual(reopened.set_review(response.analysis_id, event_id, "dismissed").review_status, "dismissed")
        with self.assertRaises(NotFoundError):
            reopened.set_review(response.analysis_id, "f" * 64, "reviewed")

    def test_failed_event_insert_rolls_back_entire_batch(self):
        with self.repository.connection() as connection:
            connection.execute("""CREATE TRIGGER fail_second BEFORE INSERT ON events
                                   WHEN NEW.input_position = 1
                                   BEGIN SELECT RAISE(ABORT, 'simulated failure'); END""")
        with self.assertRaises(StorageError):
            analyze_batch(self.request, self.bundle, DEMO_ASSETS, self.repository, perf_counter())
        with self.repository.connection() as connection:
            self.assertEqual(connection.execute("SELECT count(*) FROM analyses").fetchone()[0], 0)
            self.assertEqual(connection.execute("SELECT count(*) FROM events").fetchone()[0], 0)

    def test_bundle_rejects_corrupted_model_before_loading(self):
        directory = self.repository.path.parent / "model"
        shutil.copytree(self.directory / "model", directory)
        model_file = directory / "model.joblib"
        model_file.write_bytes(model_file.read_bytes() + b"changed")
        with self.assertRaisesRegex(ValueError, "hash"):
            load_bundle(directory)
