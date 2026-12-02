"""PayVision REST inference API."""

import json
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from functools import partial
from time import perf_counter
from typing import Protocol
from uuid import uuid4

import anyio
from fastapi import FastAPI, HTTPException, Request, Response
from PIL import Image
from prometheus_client import CONTENT_TYPE_LATEST

from payvision.config import Settings
from payvision.image_input import decode_image, read_image_body
from payvision.inference_policy import (
    ExtractionDecision,
    InferenceMode,
)
from payvision.observability import ServiceMetrics

logger = logging.getLogger(__name__)


class InferenceEngine(Protocol):
    """Interface required by the API layer."""

    def extract(
        self,
        image: Image.Image,
        *,
        mode: InferenceMode,
    ) -> ExtractionDecision: ...


def build_engine(settings: Settings) -> InferenceEngine:
    """Construct the real inference engine."""

    from payvision.vlm import ReceiptInferenceEngine

    return ReceiptInferenceEngine(
        settings.adapter_dir,
        device=settings.device,
        release_dir=settings.release_dir,
    )


def create_app(
    settings: Settings | None = None,
    *,
    engine_factory: Callable[[Settings], InferenceEngine] = build_engine,
) -> FastAPI:
    """Create a configurable and testable API application."""

    config = settings if settings is not None else Settings()
    metrics = ServiceMetrics()

    @asynccontextmanager
    async def lifespan(
        application: FastAPI,
    ) -> AsyncIterator[None]:
        application.state.engine = await anyio.to_thread.run_sync(
            engine_factory,
            config,
        )

        application.state.admission = anyio.Semaphore(1)

        try:
            yield
        finally:
            application.state.engine = None

    application = FastAPI(
        title="PayVision",
        description=(
            "Multimodal payment receipt extraction. "
            "Extracted amounts are candidates, not "
            "financial authorizations."
        ),
        version="0.1.0",
        lifespan=lifespan,
    )

    @application.middleware("http")
    async def request_context(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        request_id = str(uuid4())
        request.state.request_id = request_id

        start = perf_counter()
        status_code = 500

        try:
            response = await call_next(request)

            status_code = response.status_code
            response.headers["X-Request-ID"] = request_id

            return response

        finally:
            duration = perf_counter() - start

            route = getattr(
                request.scope.get("route"),
                "path",
                "unmatched",
            )

            if route != "/metrics":
                metrics.record(
                    route=route,
                    status=status_code,
                    duration=duration,
                )

                logger.info(
                    json.dumps(
                        {
                            "event": "http_request",
                            "request_id": request_id,
                            "route": route,
                            "status": status_code,
                            "latency_ms": round(duration * 1000, 2),
                        }
                    )
                )

    @application.get(
        "/metrics",
        include_in_schema=False,
    )
    async def operational_metrics() -> Response:
        return Response(
            content=metrics.render(),
            headers={
                "Content-Type": CONTENT_TYPE_LATEST,
            },
        )

    @application.get("/health/live")
    async def liveness() -> dict[str, str]:
        return {"status": "alive"}

    @application.get("/health/ready")
    async def readiness(
        request: Request,
    ) -> dict[str, str]:
        if getattr(request.app.state, "engine", None) is None:
            raise HTTPException(
                status_code=503,
                detail="Inference engine unavailable",
            )

        return {"status": "ready"}

    @application.post(
        "/v1/receipts/extract",
        response_model=ExtractionDecision,
        openapi_extra={
            "requestBody": {
                "required": True,
                "content": {
                    "image/png": {
                        "schema": {
                            "type": "string",
                            "format": "binary",
                        }
                    },
                    "image/jpeg": {
                        "schema": {
                            "type": "string",
                            "format": "binary",
                        }
                    },
                },
            }
        },
    )
    async def extract_receipt(
        request: Request,
        mode: InferenceMode = "standard",
    ) -> ExtractionDecision:
        engine: InferenceEngine = request.app.state.engine

        admission: anyio.Semaphore = request.app.state.admission

        try:
            admission.acquire_nowait()

        except anyio.WouldBlock as exc:
            raise HTTPException(
                status_code=503,
                detail="Inference service busy",
                headers={"Retry-After": "5"},
            ) from exc

        try:
            data, content_type = await read_image_body(
                request,
                config,
            )

            image = await anyio.to_thread.run_sync(
                decode_image,
                data,
                content_type,
                config,
            )

            with image:
                try:
                    return await anyio.to_thread.run_sync(
                        partial(
                            engine.extract,
                            image,
                            mode=mode,
                        )
                    )

                except Exception as exc:
                    logger.error(
                        json.dumps(
                            {
                                "event": "inference_failed",
                                "request_id": request.state.request_id,
                                "error_type": type(exc).__name__,
                            }
                        )
                    )

                    raise HTTPException(
                        status_code=500,
                        detail="Inference failed",
                    ) from exc

        finally:
            admission.release()

    return application


app = create_app()
