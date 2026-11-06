import http.client
import json
import os
from collections.abc import Sequence
from contextlib import closing
from urllib.parse import quote

from pydantic import ValidationError

from .contracts import (
    SCHEMA_VERSION, AnalyzeResponse, Event, Payload, ReviewResult, ReviewStatus, StoredAnalysis,
)


class ClientError(Exception):
    pass


class ApiClient:
    def __init__(self, port: int | None = None):
        self.port = port if port is not None else int(os.environ.get("CAPSTONE_API_PORT", "8000"))

    def _request(self, method: str, path: str, schema: type[Payload], payload: dict | None = None) -> Payload:
        body = json.dumps(payload).encode("utf-8") if payload is not None else None
        headers = {"Content-Type": "application/json"} if body is not None else {}
        try:
            with closing(http.client.HTTPConnection("127.0.0.1", self.port, timeout=15)) as connection:
                connection.request(method, path, body=body, headers=headers)
                response = connection.getresponse()
                raw = response.read()
        except (OSError, http.client.HTTPException) as error:
            if method in {"POST", "PATCH"}:
                raise ClientError("Connection interrupted. The save outcome is unknown.") from error
            raise ClientError("Could not reach FastAPI. Check that it is running locally.") from error

        if response.status != 200:
            try:
                problem = json.loads(raw)["error"]
                message = f"{problem['message']} Request ID {problem['request_id']}."
                if problem.get("details"):
                    first = problem["details"][0]
                    message += f" {first['field']} — {first['issue']}"
            except (KeyError, IndexError, TypeError, ValueError):
                message = f"The API returned HTTP {response.status}."
            raise ClientError(message)
        try:
            return schema.model_validate_json(raw)
        except ValidationError as error:
            raise ClientError("The API returned an invalid response.") from error

    @staticmethod
    def _check_order(response: AnalyzeResponse, records: Sequence[Event]) -> None:
        if response.record_count != len(records) or [result.event_id for result in response.results] != [
            record.event_id for record in records
        ]:
            raise ClientError("The API results do not match the submitted records.")

    def analyze(self, records: Sequence[Event]) -> StoredAnalysis:
        response = self._request("POST", "/v1/analyze", AnalyzeResponse, {
            "schema_version": SCHEMA_VERSION, "records": [record.model_dump() for record in records],
        })
        self._check_order(response, records)
        return StoredAnalysis(**response.model_dump(), records=list(records))

    def get_analysis(self, analysis_id: str) -> StoredAnalysis:
        response = self._request("GET", f"/v1/analyses/{quote(analysis_id, safe='')}", StoredAnalysis)
        self._check_order(response, response.records)
        if response.analysis_id != analysis_id:
            raise ClientError("The API returned a different analysis ID.")
        return response

    def set_review(self, analysis_id: str, event_id: str, status: ReviewStatus) -> ReviewResult:
        response = self._request("PATCH", f"/v1/analyses/{analysis_id}/events/{event_id}/review", ReviewResult,
                                 {"review_status": status})
        if (response.analysis_id, response.event_id, response.review_status) != (analysis_id, event_id, status):
            raise ClientError("The API returned a different review decision.")
        return response
