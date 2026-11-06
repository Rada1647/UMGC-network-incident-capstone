"""Start both local processes and verify analysis and review across an API restart."""

import argparse
import http.client
import json
import os
import socket
import subprocess
import sys
from collections import Counter
from contextlib import closing, contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep

from capstone.client import ApiClient
from capstone.csv_adapter import parse_export
from capstone.demo import build_demo


def free_ports() -> tuple[int, int]:
    with socket.socket() as first, socket.socket() as second:
        first.bind(("127.0.0.1", 0))
        second.bind(("127.0.0.1", 0))
        return first.getsockname()[1], second.getsockname()[1]


@contextmanager
def running_service(arguments, env, port: int, health_path: str, log: Path):
    with log.open("wb") as output:
        with subprocess.Popen([sys.executable, "-m", *arguments], env=env, stdout=output,
                              stderr=subprocess.STDOUT) as process:
            try:
                deadline = monotonic() + 30
                while monotonic() < deadline and process.poll() is None:
                    try:
                        with closing(http.client.HTTPConnection("127.0.0.1", port, timeout=1)) as connection:
                            connection.request("GET", health_path)
                            if connection.getresponse().status == 200:
                                break
                    except (OSError, http.client.HTTPException):
                        pass
                    sleep(0.2)
                else:
                    raise RuntimeError(f"Service did not become ready. See {log}.")
                yield process
            finally:
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        process.kill()


def smoke_test(logs: Path, directory: Path) -> None:
    logs.mkdir(parents=True, exist_ok=True)
    fixture = build_demo(directory)
    imported = parse_export(fixture.read_bytes())
    assert not imported.errors, imported.errors
    assert len(imported.records) == 30
    api_port, dashboard_port = free_ports()
    env = dict(os.environ, CAPSTONE_DATA_DIR=str(directory), CAPSTONE_API_PORT=str(api_port))
    api = ["uvicorn", "capstone.api:app", "--host", "127.0.0.1", "--port", str(api_port), "--workers", "1"]
    dashboard = ["streamlit", "run", "dashboard.py", "--server.headless", "true", "--server.port", str(dashboard_port)]
    client = ApiClient(port=api_port)

    with running_service(dashboard, env, dashboard_port, "/", logs / "streamlit.log"):
        with running_service(api, env, api_port, "/v1/health", logs / "fastapi.log") as first_api:
            analysis = client.analyze(imported.records)
            assert analysis.record_count == len(imported.records)
            event = next(result for result in analysis.results if "REPEATED_ACTIVITY" in result.reasons)
            review = client.set_review(analysis.analysis_id, event.event_id, "reviewed")
            assert review.review_updated_at
            expected = analysis.model_copy(deep=True)
            expected_event = next(result for result in expected.results if result.event_id == event.event_id)
            expected_event.review_status = "reviewed"
            expected_event.review_updated_at = review.review_updated_at
            assert client.get_analysis(analysis.analysis_id) == expected
            (logs / "expected-analysis.json").write_text(expected.model_dump_json(indent=2) + "\n", encoding="utf-8")

        assert first_api.poll() is not None, "The original FastAPI process must stop before reopening."
        with running_service(api, env, api_port, "/v1/health", logs / "fastapi-restart.log") as restarted_api:
            assert restarted_api.pid != first_api.pid
            reopened = client.get_analysis(analysis.analysis_id)
            assert reopened == expected, "All inputs, scores, review fields, and metadata must survive restart."
            (logs / "reopened-analysis.json").write_text(reopened.model_dump_json(indent=2) + "\n", encoding="utf-8")
            summary = {
                "analysis_id": analysis.analysis_id,
                "record_count": analysis.record_count,
                "priorities": dict(Counter(result.priority for result in analysis.results)),
                "first_api_pid": first_api.pid,
                "first_api_exit_code": first_api.returncode,
                "restarted_api_pid": restarted_api.pid,
                "review_event_id": event.event_id,
                "review_status": review.review_status,
                "review_updated_at": review.review_updated_at,
                "entire_analysis_equal_after_restart": reopened == expected,
            }
            (logs / "restart-summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(f"PASS: both processes started, {analysis.record_count} synthetic flows scored, review reopened after restart.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--logs", type=Path, default=Path("evidence"))
    args = parser.parse_args()
    with TemporaryDirectory() as temporary:
        smoke_test(args.logs, Path(temporary))


if __name__ == "__main__":
    main()
