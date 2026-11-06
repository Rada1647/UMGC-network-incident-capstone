import json
from datetime import UTC, datetime
from typing import Annotated, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field, field_validator

SCHEMA_VERSION = "1.0"
MAX_RECORDS = 1_000
MAX_OFFLINE_RECORDS = 10_000
MAX_BYTES = 2 * 1024 * 1024
EVENT_ID_PATTERN = r"^[a-f0-9]{64}$"
ANALYSIS_ID_PATTERN = r"^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$"
FEATURES = ("duration_us", "fwd_packets", "bwd_packets", "fwd_bytes", "bwd_bytes")
CSV_FIELDS = ("event_id", "event_time", "source_id", "asset_id", *FEATURES)

EventId = Annotated[str, Field(pattern=EVENT_ID_PATTERN)]
AnalysisId = Annotated[str, Field(pattern=ANALYSIS_ID_PATTERN)]
Alias = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")]
Version = Annotated[str, Field(pattern=r"^[A-Za-z0-9._-]{1,64}$")]
LargeCount = Annotated[int, Field(ge=0, le=1_000_000_000_000)]
PacketCount = Annotated[int, Field(ge=0, le=1_000_000_000)]
ReviewStatus = Literal["unreviewed", "reviewed", "dismissed"]
Priority = Literal["low", "medium", "high"]
Reason = Literal["BELOW_THRESHOLD", "ANOMALY_THRESHOLD", "CRITICAL_ASSET", "REPEATED_ACTIVITY"]


def event_time_key(value: str) -> tuple[int, str]:
    second = datetime.fromisoformat(value[:19]).replace(tzinfo=UTC)
    # Compare fractional seconds exactly, including sub-microsecond timestamps.
    return int(second.timestamp()), value[20:-1].rstrip("0")


def utc_now() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


class Contract(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", allow_inf_nan=False)


Payload = TypeVar("Payload", bound=Contract)


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate JSON keys.")
    return fields


def _reject_constant(value: str) -> None:
    raise ValueError("Nonstandard JSON number.")


def parse_payload(raw: bytes, schema: type[Payload]) -> Payload:
    value = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object, parse_constant=_reject_constant)
    return schema.model_validate(value)


class Event(Contract):
    event_id: EventId
    event_time: Annotated[
        str, Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\.[0-9]+)?Z$")
    ]
    source_id: Alias
    asset_id: Alias
    duration_us: LargeCount
    fwd_packets: PacketCount
    bwd_packets: PacketCount
    fwd_bytes: LargeCount
    bwd_bytes: LargeCount

    @field_validator("event_time")
    @classmethod
    def valid_calendar_time(cls, value: str) -> str:
        try:
            event_time_key(value)
        except ValueError:
            raise ValueError("Expected a valid UTC calendar time.") from None
        return value


class AnalyzeRequest(Contract):
    schema_version: Literal["1.0"]
    records: Annotated[list[Event], Field(min_length=1, max_length=MAX_RECORDS)]

    @field_validator("records")
    @classmethod
    def unique_event_ids(cls, value: list[Event]) -> list[Event]:
        if len({event.event_id for event in value}) != len(value):
            raise ValueError("Event IDs must be unique within the request.")
        return value


class ReviewRequest(Contract):
    review_status: ReviewStatus


class AssetConfig(Contract):
    version: Version
    importance: dict[Alias, Literal["standard", "critical"]]


class Result(Contract):
    event_id: EventId
    anomaly_score: float
    is_anomaly: bool
    priority: Priority
    repeat_count: Annotated[int, Field(ge=0, le=MAX_RECORDS)]
    reasons: list[Reason]
    review_status: ReviewStatus = "unreviewed"
    review_updated_at: str | None = None


class Warning(Contract):
    event_id: EventId
    code: Literal["UNKNOWN_ASSET_DEFAULTED"] = "UNKNOWN_ASSET_DEFAULTED"


class AnalyzeResponse(Contract):
    schema_version: Literal["1.0"]
    analysis_id: AnalysisId
    created_at: str
    model_version: Version
    asset_config_version: Version
    threshold: float
    record_count: Annotated[int, Field(ge=1, le=MAX_RECORDS)]
    processing_ms: Annotated[float, Field(ge=0)]
    warnings: list[Warning]
    results: list[Result]


class StoredAnalysis(AnalyzeResponse):
    records: list[Event]


class ReviewResult(ReviewRequest):
    analysis_id: AnalysisId
    event_id: EventId
    review_updated_at: str | None
