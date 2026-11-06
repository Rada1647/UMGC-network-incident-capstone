from bisect import bisect_left, bisect_right
from collections import defaultdict
from collections.abc import Sequence
from time import perf_counter
from uuid import uuid4

from .contracts import (
    SCHEMA_VERSION, AnalyzeRequest, AnalyzeResponse, AssetConfig, Event, Priority, Reason, Result, Warning,
    event_time_key, utc_now,
)
from .model import ModelBundle, prepare_features
from .storage import Repository


def rank_events(
    records: Sequence[Event], scores: Sequence[float], threshold: float, assets: AssetConfig,
) -> tuple[list[Result], list[Warning]]:
    flagged_times: dict[tuple[str, str], list[tuple[int, str]]] = defaultdict(list)
    times = [event_time_key(record.event_time) for record in records]
    for record, score, time in zip(records, scores, times, strict=True):
        if score >= threshold:
            flagged_times[record.source_id, record.asset_id].append(time)
    for group in flagged_times.values():
        group.sort()

    results = []
    warnings = []
    for record, score, time in zip(records, scores, times, strict=True):
        group = flagged_times.get((record.source_id, record.asset_id), ())
        window_start = (time[0] - 300, time[1])
        repeats = bisect_right(group, time) - bisect_left(group, window_start)
        is_anomaly = score >= threshold
        priority: Priority = "low"
        reasons: list[Reason] = ["BELOW_THRESHOLD"]

        importance = assets.importance.get(record.asset_id)
        if importance is None:
            warnings.append(Warning(event_id=record.event_id))
        if is_anomaly:
            reasons = ["ANOMALY_THRESHOLD"]
            if importance == "critical":
                reasons.append("CRITICAL_ASSET")
            if repeats >= 3:
                reasons.append("REPEATED_ACTIVITY")
            priority = "high" if len(reasons) > 1 else "medium"

        results.append(Result(
            event_id=record.event_id, anomaly_score=float(score), is_anomaly=bool(is_anomaly),
            priority=priority, repeat_count=repeats, reasons=reasons,
        ))
    return results, warnings


def analyze_batch(
    request: AnalyzeRequest, model: ModelBundle, assets: AssetConfig, repository: Repository, started_at: float,
) -> AnalyzeResponse:
    scores = model.score(prepare_features(request.records))
    results, warnings = rank_events(request.records, scores, model.manifest.threshold, assets)
    response = AnalyzeResponse(
        schema_version=SCHEMA_VERSION, analysis_id=str(uuid4()), created_at=utc_now(),
        model_version=model.manifest.model_version,
        asset_config_version=assets.version, threshold=model.manifest.threshold, record_count=len(results),
        processing_ms=(perf_counter() - started_at) * 1000, warnings=warnings, results=results,
    )
    repository.save_analysis(response, request.records)
    return response
