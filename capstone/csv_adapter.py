import csv
import io
from dataclasses import dataclass, field

from pydantic import ValidationError

from .contracts import CSV_FIELDS, FEATURES, MAX_BYTES, MAX_RECORDS, Event


@dataclass
class RowError:
    row_number: int
    issues: list[str]


@dataclass
class ImportResult:
    records: list[Event] = field(default_factory=list)
    errors: list[RowError] = field(default_factory=list)
    duplicates_removed: int = 0


def parse_export(csv_bytes: bytes) -> ImportResult:
    if len(csv_bytes) > MAX_BYTES:
        return ImportResult(errors=[RowError(0, ["CSV exceeds 2 MiB."])])
    try:
        text = csv_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        return ImportResult(errors=[RowError(0, ["CSV must use UTF-8."])])

    rows = csv.reader(io.StringIO(text, newline=""), strict=True)
    result = ImportResult()
    seen: dict[str, Event] = {}
    try:
        if next(rows, []) != list(CSV_FIELDS):
            return ImportResult(errors=[RowError(1, ["Expected columns in order: " + ", ".join(CSV_FIELDS)])])
        for number, row in enumerate(rows, start=2):
            if number > MAX_RECORDS + 1:
                result.errors.append(RowError(number, ["CSV exceeds 1,000 data rows."]))
                break
            if len(row) != len(CSV_FIELDS):
                result.errors.append(RowError(number, ["Expected nine fields."]))
                continue

            values: dict[str, str | int] = dict(zip(CSV_FIELDS, row, strict=True))
            for name, value in zip(FEATURES, row[-len(FEATURES):], strict=True):
                if value.isascii() and value.isdecimal():
                    # Strip leading zeros before conversion and leave oversized values for validation.
                    digits = value.lstrip("0") or "0"
                    if len(digits) <= 13:
                        values[name] = int(digits)
            try:
                event = Event.model_validate(values)
            except ValidationError as error:
                issues = [
                    f"{issue['loc'][0]}: {issue['msg']}"
                    for issue in error.errors(include_input=False, include_context=False)
                ]
                result.errors.append(RowError(number, issues))
                continue

            previous = seen.get(event.event_id)
            if previous is None:
                seen[event.event_id] = event
                result.records.append(event)
            elif event == previous:
                result.duplicates_removed += 1
            else:
                result.errors.append(RowError(number, ["This event ID has conflicting field values."]))
    except csv.Error:
        result.errors.append(RowError(rows.line_num, ["Malformed CSV record."]))

    if result.errors:
        result.records.clear()
    elif not result.records:
        result.errors.append(RowError(0, ["The CSV has no data rows."]))
    return result
