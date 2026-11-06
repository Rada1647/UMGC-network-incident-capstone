import unittest
from concurrent.futures import ThreadPoolExecutor
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event as ThreadEvent
from unittest.mock import patch
from uuid import uuid4

from capstone.contracts import MAX_BYTES, SCHEMA_VERSION
from capstone.csv_adapter import parse_export
from capstone.demo import build_demo

HAS_HTTP_DEPS = find_spec("fastapi") is not None and find_spec("httpx") is not None
if HAS_HTTP_DEPS:
    from fastapi.testclient import TestClient

    from capstone.api import analyze_batch, create_app


@unittest.skipUnless(HAS_HTTP_DEPS, "Install requirements-dev.txt to run FastAPI tests.")
class ApiTests(unittest.TestCase):
    def setUp(self):
        self.directory = Path(self.enterContext(TemporaryDirectory()))
        csv_file = build_demo(self.directory)
        imported = parse_export(csv_file.read_bytes())
        self.payload = {"schema_version": SCHEMA_VERSION, "records": [record.model_dump() for record in imported.records]}
        self.client = self.enterContext(TestClient(create_app(self.directory)))

    def assert_error(self, response, status, code):
        self.assertEqual(response.status_code, status, response.text)
        problem = response.json()["error"]
        self.assertEqual(problem["code"], code)
        self.assertTrue(problem["request_id"])

    def test_validation_envelope_and_openapi(self):
        self.assertEqual(self.client.get("/v1/health").status_code, 200)
        self.assert_error(self.client.get("/v1/health?debug=1"), 422, "VALIDATION_ERROR")
        self.assert_error(self.client.post("/v1/analyze", content=b"{}"), 415, "UNSUPPORTED_MEDIA_TYPE")
        for raw, status, code in (
            (b'{"records":[],"records":[]}', 400, "INVALID_JSON"),
            (b" " * (MAX_BYTES + 1), 413, "PAYLOAD_TOO_LARGE"),
            (b'{"schema_version":"1.0","records":[]}', 422, "VALIDATION_ERROR"),
        ):
            response = self.client.post("/v1/analyze", content=raw, headers={"Content-Type": "application/json"})
            self.assert_error(response, status, code)
        self.assert_error(self.client.get("/v1/analyses/invalid-id"), 422, "VALIDATION_ERROR")
        self.assert_error(self.client.get(f"/v1/analyses/{uuid4()}"), 404, "NOT_FOUND")
        document = self.client.get("/openapi.json").json()
        request_schema = document["paths"]["/v1/analyze"]["post"]["requestBody"]["content"]["application/json"]["schema"]
        self.assertIn(request_schema["properties"]["records"]["items"]["$ref"].split("/")[-1],
                      document["components"]["schemas"])

    def test_saved_review_readable_without_model(self):
        response = self.client.post("/v1/analyze", json=self.payload)
        self.assertEqual(response.status_code, 200, response.text)
        run = response.json()
        path = f"/v1/analyses/{run['analysis_id']}"
        event_id = run["results"][0]["event_id"]
        review = self.client.patch(f"{path}/events/{event_id}/review", json={"review_status": "reviewed"})
        self.assertEqual(review.status_code, 200, review.text)

        (self.directory / "model" / "model.joblib").unlink()
        with TestClient(create_app(self.directory)) as restarted:
            self.assert_error(restarted.get("/v1/health"), 503, "SERVICE_NOT_READY")
            self.assert_error(restarted.post("/v1/analyze", json=self.payload), 503, "SERVICE_NOT_READY")
            saved = restarted.get(path)
            self.assertEqual(saved.status_code, 200, saved.text)
            stored = saved.json()
            self.assertEqual(stored["records"], self.payload["records"])
            self.assertEqual(stored["results"][0]["review_status"], "reviewed")
            self.assertEqual(stored["results"][0]["anomaly_score"], run["results"][0]["anomaly_score"])

    def test_second_analysis_is_rejected_while_first_is_running(self):
        entered = ThreadEvent()
        release = ThreadEvent()

        def blocking_analysis(*args):
            entered.set()
            if not release.wait(timeout=10):
                raise TimeoutError("The test did not release the scorer.")
            return analyze_batch(*args)

        with patch("capstone.api.analyze_batch", side_effect=blocking_analysis), ThreadPoolExecutor() as pool:
            first = pool.submit(self.client.post, "/v1/analyze", json=self.payload)
            try:
                self.assertTrue(entered.wait(timeout=5))
                self.assertEqual(self.client.get("/v1/health").status_code, 200)
                second = self.client.post("/v1/analyze", json=self.payload)
                self.assert_error(second, 429, "ANALYSIS_BUSY")
                self.assertEqual(second.headers["Retry-After"], "2")
            finally:
                release.set()
            self.assertEqual(first.result(timeout=10).status_code, 200)
