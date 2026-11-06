import json
import sqlite3
from collections.abc import Iterator, Sequence
from contextlib import closing, contextmanager
from pathlib import Path

from .contracts import AnalyzeResponse, Event, Result, ReviewResult, ReviewStatus, StoredAnalysis, utc_now

SCHEMA = """
CREATE TABLE IF NOT EXISTS analyses (
    analysis_id TEXT PRIMARY KEY NOT NULL,
    schema_version TEXT NOT NULL,
    created_at TEXT NOT NULL,
    model_version TEXT NOT NULL,
    asset_config_version TEXT NOT NULL,
    threshold REAL NOT NULL,
    record_count INTEGER NOT NULL CHECK (record_count BETWEEN 1 AND 1000),
    processing_ms REAL NOT NULL CHECK (processing_ms >= 0),
    warnings_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS events (
    analysis_id TEXT NOT NULL REFERENCES analyses (analysis_id),
    event_id TEXT NOT NULL,
    input_position INTEGER NOT NULL CHECK (input_position >= 0),
    input_json TEXT NOT NULL,
    anomaly_score REAL NOT NULL,
    is_anomaly INTEGER NOT NULL CHECK (is_anomaly IN (0, 1)),
    priority TEXT NOT NULL CHECK (priority IN ('low', 'medium', 'high')),
    repeat_count INTEGER NOT NULL CHECK (repeat_count BETWEEN 0 AND 1000),
    reasons_json TEXT NOT NULL,
    review_status TEXT NOT NULL CHECK (review_status IN ('unreviewed', 'reviewed', 'dismissed')),
    review_updated_at TEXT,
    PRIMARY KEY (analysis_id, event_id),
    UNIQUE (analysis_id, input_position)
);
"""


class StorageError(Exception):
    pass


class NotFoundError(Exception):
    pass


class Repository:
    def __init__(self, path: Path):
        self.path = path

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        try:
            with closing(sqlite3.connect(self.path, timeout=3)) as connection:
                connection.execute("PRAGMA foreign_keys = ON")
                connection.row_factory = sqlite3.Row
                with connection:
                    yield connection
        except sqlite3.Error as error:
            raise StorageError("SQLite operation failed.") from error

    def initialize(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
        except OSError as error:
            raise StorageError("Could not create the SQLite directory.") from error
        with self.connection() as connection:
            connection.executescript("BEGIN;\n" + SCHEMA + "\nCOMMIT;")

    def check(self) -> None:
        with self.connection() as connection:
            connection.execute("SELECT 1 FROM analyses LIMIT 1").fetchone()
            connection.execute("SELECT 1 FROM events LIMIT 1").fetchone()

    def save_analysis(self, response: AnalyzeResponse, records: Sequence[Event]) -> None:
        with self.connection() as connection:
            connection.execute(
                """INSERT INTO analyses (analysis_id, schema_version, created_at, model_version,
                   asset_config_version, threshold, record_count, processing_ms, warnings_json)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    response.analysis_id, response.schema_version, response.created_at, response.model_version,
                    response.asset_config_version, response.threshold, response.record_count,
                    response.processing_ms, json.dumps([warning.model_dump() for warning in response.warnings]),
                ),
            )
            connection.executemany(
                """INSERT INTO events (analysis_id, event_id, input_position, input_json, anomaly_score,
                   is_anomaly, priority, repeat_count, reasons_json, review_status, review_updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    (
                        response.analysis_id, result.event_id, position, record.model_dump_json(),
                        result.anomaly_score, int(result.is_anomaly), result.priority, result.repeat_count,
                        json.dumps(result.reasons), result.review_status, result.review_updated_at,
                    )
                    for position, (record, result) in enumerate(zip(records, response.results, strict=True))
                ),
            )

    def get_analysis(self, analysis_id: str) -> StoredAnalysis:
        with self.connection() as connection:
            analysis = connection.execute(
                "SELECT * FROM analyses WHERE analysis_id = ?", (analysis_id,),
            ).fetchone()
            if analysis is None:
                raise NotFoundError("Analysis not found.")
            rows = connection.execute(
                "SELECT * FROM events WHERE analysis_id = ? ORDER BY input_position", (analysis_id,),
            ).fetchall()

        metadata = dict(analysis)
        warnings = json.loads(metadata.pop("warnings_json"))
        return StoredAnalysis(
            **metadata,
            warnings=warnings,
            records=[Event.model_validate_json(row["input_json"]) for row in rows],
            results=[
                Result(
                    event_id=row["event_id"], anomaly_score=row["anomaly_score"],
                    is_anomaly=bool(row["is_anomaly"]), priority=row["priority"],
                    repeat_count=row["repeat_count"], reasons=json.loads(row["reasons_json"]),
                    review_status=row["review_status"], review_updated_at=row["review_updated_at"],
                )
                for row in rows
            ],
        )

    def set_review(self, analysis_id: str, event_id: str, status: ReviewStatus) -> ReviewResult:
        with self.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT review_status, review_updated_at FROM events WHERE analysis_id = ? AND event_id = ?",
                (analysis_id, event_id),
            ).fetchone()
            if row is None:
                raise NotFoundError("Event not found in the analysis.")
            updated_at = row["review_updated_at"]
            if row["review_status"] != status:
                updated_at = utc_now()
                connection.execute(
                    """UPDATE events SET review_status = ?, review_updated_at = ?
                       WHERE analysis_id = ? AND event_id = ?""",
                    (status, updated_at, analysis_id, event_id),
                )
        return ReviewResult(
            analysis_id=analysis_id, event_id=event_id, review_status=status, review_updated_at=updated_at,
        )
