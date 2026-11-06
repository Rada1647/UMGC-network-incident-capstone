import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path
from threading import Lock
from time import perf_counter
from typing import Annotated
from uuid import uuid4

from fastapi import Depends, FastAPI, Path as PathParameter, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException

from .analysis import analyze_batch
from .contracts import (
    ANALYSIS_ID_PATTERN, EVENT_ID_PATTERN, MAX_BYTES, SCHEMA_VERSION, AnalyzeRequest, AnalyzeResponse,
    AssetConfig, Contract, Payload, ReviewRequest, ReviewResult, StoredAnalysis, parse_payload,
)
from .model import load_bundle
from .storage import NotFoundError, Repository, StorageError

logger = logging.getLogger(__name__)
AnalysisPath = Annotated[str, PathParameter(pattern=ANALYSIS_ID_PATTERN)]
EventPath = Annotated[str, PathParameter(pattern=EVENT_ID_PATTERN)]


class ApiProblem(Exception):
    def __init__(self, status: int, code: str, message: str, details=None, headers=None):
        super().__init__(message)
        self.status = status
        self.code = code
        self.details = details or []
        self.headers = headers


def error_response(problem: ApiProblem, request_id: str | None = None) -> JSONResponse:
    return JSONResponse(
        {"error": {
            "code": problem.code, "message": str(problem),
            "request_id": request_id or str(uuid4()), "details": problem.details,
        }},
        status_code=problem.status, headers=problem.headers,
    )


def validation_problem(issues) -> ApiProblem:
    details = []
    for issue in issues:
        field = ""
        for part in issue["loc"]:
            if part in ("path", "body") and not field:
                continue
            if isinstance(part, int):
                field += f"[{part}]"
            elif issue["type"] != "extra_forbidden":
                field = f"{field}.{part}" if field else str(part)
        details.append({"field": field or "request", "issue": issue["msg"]})
    return ApiProblem(422, "VALIDATION_ERROR", "Invalid request.", details)


async def reject_query(request: Request) -> None:
    if request.scope["query_string"]:
        raise ApiProblem(422, "VALIDATION_ERROR", "This endpoint does not accept query parameters.")


async def read_body(request: Request) -> bytes:
    media_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if media_type != "application/json":
        raise ApiProblem(415, "UNSUPPORTED_MEDIA_TYPE", "Send an application/json body.")
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > MAX_BYTES:
            raise ApiProblem(413, "PAYLOAD_TOO_LARGE", "JSON exceeds 2 MiB.")
        body.extend(chunk)
    return bytes(body)


def validate_body(raw: bytes, schema: type[Payload]) -> Payload:
    try:
        return parse_payload(raw, schema)
    except ValidationError as error:
        raise validation_problem(error.errors(include_input=False, include_context=False)) from None
    except (ValueError, RecursionError):
        raise ApiProblem(400, "INVALID_JSON", "Expected valid UTF-8 JSON with unique keys.") from None


def request_docs(schema: type[Contract]) -> dict:
    # Event is also part of StoredAnalysis and is registered as an OpenAPI component.
    body = schema.model_json_schema(ref_template="#/components/schemas/{model}")
    body.pop("$defs", None)
    return {"requestBody": {"required": True, "content": {"application/json": {"schema": body}}}}


def create_app(directory: Path | None = None) -> FastAPI:
    directory = directory if directory is not None else Path(os.environ.get("CAPSTONE_DATA_DIR", "var"))
    repository = Repository(directory / "analyses.sqlite3")
    active = Lock()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.model = None
        app.state.assets = None
        try:
            repository.initialize()
        except StorageError:
            logger.error("Could not initialize the local analysis database.")
        try:
            app.state.model = load_bundle(directory / "model")
            app.state.assets = AssetConfig.model_validate_json((directory / "assets.json").read_bytes())
        except Exception as error:
            logger.error("Could not load the analysis configuration (%s).", type(error).__name__)
        yield

    app = FastAPI(title="Network Incident Analysis API", version=SCHEMA_VERSION, lifespan=lifespan,
                  dependencies=[Depends(reject_query)])

    @app.middleware("http")
    async def unexpected_error(request: Request, call_next):
        try:
            return await call_next(request)
        except Exception as error:
            request_id = str(uuid4())
            logger.error("Request %s failed (%s).", request_id, type(error).__name__)
            return error_response(ApiProblem(500, "ANALYSIS_FAILED", "Unexpected processing error."), request_id)

    @app.exception_handler(ApiProblem)
    async def handle_problem(_request: Request, error: ApiProblem):
        return error_response(error)

    @app.exception_handler(RequestValidationError)
    async def handle_validation(_request: Request, error: RequestValidationError):
        return error_response(validation_problem(error.errors()))

    @app.exception_handler(NotFoundError)
    async def handle_missing(_request: Request, error: NotFoundError):
        return error_response(ApiProblem(404, "NOT_FOUND", str(error)))

    @app.exception_handler(StorageError)
    async def handle_storage(_request: Request, _error: StorageError):
        return error_response(ApiProblem(503, "STORAGE_UNAVAILABLE", "The local database is unavailable."))

    @app.exception_handler(HTTPException)
    async def handle_http(_request: Request, error: HTTPException):
        code = "NOT_FOUND" if error.status_code == 404 else "HTTP_ERROR"
        return error_response(ApiProblem(error.status_code, code, str(error.detail), headers=error.headers))

    def ready():
        model, assets = app.state.model, app.state.assets
        if model is None or assets is None:
            raise ApiProblem(503, "SERVICE_NOT_READY", "The local model or asset configuration is unavailable.")
        return model, assets

    @app.get("/v1/health")
    def health():
        model, assets = ready()
        repository.check()
        return {"status": "ready", "schema_version": SCHEMA_VERSION,
                "model_version": model.manifest.model_version, "asset_config_version": assets.version}

    def run_analysis(raw: bytes) -> AnalyzeResponse:
        if not active.acquire(blocking=False):
            raise ApiProblem(429, "ANALYSIS_BUSY", "An analysis is already running.", headers={"Retry-After": "2"})
        try:
            started_at = perf_counter()
            payload = validate_body(raw, AnalyzeRequest)
            model, assets = ready()
            return analyze_batch(payload, model, assets, repository, started_at)
        finally:
            active.release()

    @app.post("/v1/analyze", response_model=AnalyzeResponse, openapi_extra=request_docs(AnalyzeRequest))
    async def analyze(request: Request):
        raw = await read_body(request)
        return await run_in_threadpool(run_analysis, raw)

    @app.get("/v1/analyses/{analysis_id}", response_model=StoredAnalysis)
    def get_analysis(analysis_id: AnalysisPath):
        return repository.get_analysis(analysis_id)

    @app.patch("/v1/analyses/{analysis_id}/events/{event_id}/review", response_model=ReviewResult,
               openapi_extra=request_docs(ReviewRequest))
    async def set_review(analysis_id: AnalysisPath, event_id: EventPath, request: Request):
        payload = validate_body(await read_body(request), ReviewRequest)
        return await run_in_threadpool(repository.set_review, analysis_id, event_id, payload.review_status)

    return app


app = create_app()
