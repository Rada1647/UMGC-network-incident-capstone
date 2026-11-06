"""Build local synthetic inputs and a real Isolation Forest bundle for the demo."""

import argparse
import csv
import hashlib
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from random import Random

from .contracts import CSV_FIELDS, MAX_RECORDS, AssetConfig, Event
from .model import train_bundle

DEMO_ASSETS = AssetConfig(version="assets-synthetic-v1", importance={
    "asset_001": "standard", "asset_002": "standard", "asset_003": "critical",
})
DEMO_CSV = "synthetic_splunk_format.csv"


def synthetic_records(count: int, seed: int, day: int, anomalies: int = 0) -> list[Event]:
    random = Random(seed)
    start = datetime(2017, 7, day, 9, 0, tzinfo=UTC)
    records = []
    for index in range(count):
        source_id = f"host_{random.randint(4, 24):03}"
        asset_id = f"asset_{random.randint(1, 3):03}"
        duration = random.randint(50_000, 8_000_000)
        forward = random.randint(5, 70)
        backward = random.randint(2, 40)
        forward_bytes = forward * random.randint(64, 1_000)
        backward_bytes = backward * random.randint(64, 1_000)
        if index < anomalies:
            source_id, asset_id = "host_002", "asset_002"
            if index == 3:
                asset_id = "asset_003"
            if index == 4:
                source_id, asset_id = "host_003", "asset_001"
            duration, forward, backward = 900, 8_000, 4_000
            forward_bytes, backward_bytes = 7_000_000, 3_000_000
        records.append(Event(
            event_id=hashlib.sha256(f"synthetic-{seed}:{index + 1}".encode()).hexdigest(),
            event_time=(start + timedelta(seconds=15 * index)).isoformat().replace("+00:00", "Z"),
            source_id=source_id, asset_id=asset_id, duration_us=duration,
            fwd_packets=forward, bwd_packets=backward, fwd_bytes=forward_bytes, bwd_bytes=backward_bytes,
        ))
    return records


def build_demo(directory: Path, count: int = 30) -> Path:
    if not 1 <= count <= MAX_RECORDS:
        raise ValueError("Choose between 1 and 1,000 demo rows.")
    directory.mkdir(parents=True, exist_ok=True)
    training = synthetic_records(400, seed=100, day=3)
    validation = synthetic_records(200, seed=200, day=4, anomalies=10)
    labels = [index < 10 for index in range(len(validation))]
    train_bundle(directory / "model", training, validation, labels, "iforest-synthetic-v1")
    (directory / "assets.json").write_text(DEMO_ASSETS.model_dump_json(indent=2) + "\n", encoding="utf-8")

    path = directory / DEMO_CSV
    records = synthetic_records(count, seed=300, day=5, anomalies=5)
    with path.open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerows(event.model_dump() for event in records)
    return path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=Path(os.environ.get("CAPSTONE_DATA_DIR", "var")))
    parser.add_argument("--records", type=int, default=30, choices=range(1, MAX_RECORDS + 1), metavar="1..1000")
    args = parser.parse_args()
    path = build_demo(args.directory, args.records)
    print(f"Generated {path} and an offline-trained synthetic model bundle.")


if __name__ == "__main__":
    main()
