"""Build a portable CSV of stored analyst review results.

This module only formats data already returned by the API; it does not modify
model scores, SQLite review states, or the original uploaded network flows.
"""

import csv
import io

from .contracts import StoredAnalysis


EXPORT_FIELDS = (
    "analysis_id", "event_id", "event_time", "source_id", "asset_id",
    "priority", "anomaly_score", "is_anomaly", "repeat_count", "reasons",
    "review_status", "review_updated_at",
)


def export_review_csv(analysis: StoredAnalysis) -> bytes:
    """Return all analysis results as UTF-8 CSV, including review decisions."""
    records_by_id = {record.event_id: record for record in analysis.records}
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=EXPORT_FIELDS, lineterminator="\r\n")
    writer.writeheader()
    for result in analysis.results:
        record = records_by_id[result.event_id]
        writer.writerow({
            "analysis_id": analysis.analysis_id,
            "event_id": result.event_id,
            "event_time": record.event_time,
            "source_id": record.source_id,
            "asset_id": record.asset_id,
            "priority": result.priority,
            "anomaly_score": result.anomaly_score,
            "is_anomaly": result.is_anomaly,
            "repeat_count": result.repeat_count,
            "reasons": ";".join(result.reasons),
            "review_status": result.review_status,
            "review_updated_at": result.review_updated_at or "",
        })
    return stream.getvalue().encode("utf-8")
