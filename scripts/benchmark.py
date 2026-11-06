"""Time five 1,000-flow synthetic runs against the local core or the running API."""

import argparse
import platform
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from capstone.analysis import analyze_batch
from capstone.client import ApiClient
from capstone.contracts import MAX_RECORDS, SCHEMA_VERSION, AnalyzeRequest, parse_payload
from capstone.demo import DEMO_ASSETS, build_demo, synthetic_records
from capstone.model import load_bundle, package_versions
from capstone.storage import Repository


def benchmark(directory: Path, over_http: bool) -> None:
    records = synthetic_records(MAX_RECORDS, seed=300, day=5, anomalies=5)
    if over_http:
        run = ApiClient().analyze
        total_label = "client request incl. SQLite"
    else:
        build_demo(directory)
        model = load_bundle(directory / "model")
        repository = Repository(directory / "benchmark.sqlite3")
        repository.initialize()
        raw = AnalyzeRequest(schema_version=SCHEMA_VERSION, records=records).model_dump_json().encode()

        def run(_records):
            started = perf_counter()
            payload = parse_payload(raw, AnalyzeRequest)
            return analyze_batch(payload, model, DEMO_ASSETS, repository, started)

        total_label = "in-process incl. SQLite"

    warmup = run(records)
    print(f"{platform.system()} {platform.machine()} · Python {platform.python_version()} · {package_versions()}")
    print(f"{MAX_RECORDS:,} synthetic flows · model {warmup.model_version} · one warmup excluded")
    passed = 0
    for index in range(1, 6):
        started = perf_counter()
        response = run(records)
        elapsed_ms = (perf_counter() - started) * 1_000
        passed += int(response.processing_ms <= 10_000)
        print(f"Run {index}: processing {response.processing_ms:.1f} ms, {total_label} {elapsed_ms:.1f} ms")
    print(f"Processing target (≤10 s in at least four of five runs): {passed}/5.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--http", action="store_true", help="Use the running local API. Saves six analyses.")
    args = parser.parse_args()
    with TemporaryDirectory() as temporary:
        benchmark(Path(temporary), args.http)


if __name__ == "__main__":
    main()
