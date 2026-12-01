"""HTTP contract tests using a lightweight fake model."""

import io
from collections.abc import Iterator
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from payvision.api import create_app
from payvision.config import Settings
from payvision.inference_policy import (
    ExtractionDecision,
    InferenceMode,
    decide_extraction,
)
from payvision.schemas import ReceiptTotal


class FakeEngine:
    """Predict a fixed amount without loading an AI model."""

    def extract(
        self,
        image: Image.Image,
        *,
        mode: InferenceMode,
    ) -> ExtractionDecision:
        amount = ReceiptTotal(total=Decimal("59400"))

        return decide_extraction(
            mode=mode,
            primary=amount,
            secondary=amount,
        )


class FailingEngine:
    """Simulate an unexpected inference failure."""

    def extract(
        self,
        image: Image.Image,
        *,
        mode: InferenceMode,
    ) -> ExtractionDecision:
        raise RuntimeError("Internal model failure")


@pytest.fixture
def client() -> Iterator[TestClient]:
    app = create_app(
        Settings(),
        engine_factory=lambda _: FakeEngine(),
    )

    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def png_bytes() -> bytes:
    buffer = io.BytesIO()

    with Image.new("RGB", (100, 100), "white") as image:
        image.save(buffer, format="PNG")

    return buffer.getvalue()


def test_liveness(client: TestClient) -> None:
    response = client.get("/health/live")

    assert response.status_code == 200
    assert response.json() == {"status": "alive"}


def test_readiness(client: TestClient) -> None:
    response = client.get("/health/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ready"}


@pytest.mark.parametrize(
    "mode",
    ["standard", "agreement_checked"],
)
def test_valid_extraction(
    client: TestClient,
    png_bytes: bytes,
    mode: str,
) -> None:
    response = client.post(
        "/v1/receipts/extract",
        params={"mode": mode},
        content=png_bytes,
        headers={"Content-Type": "image/png"},
    )

    assert response.status_code == 200
    assert response.json()["total"] == "59400"
    assert response.json()["status"] == "candidate"
    assert response.json()["mode"] == mode
    assert response.headers["X-Request-ID"]


def test_invalid_mode(
    client: TestClient,
    png_bytes: bytes,
) -> None:
    response = client.post(
        "/v1/receipts/extract",
        params={"mode": "unsupported"},
        content=png_bytes,
        headers={"Content-Type": "image/png"},
    )

    assert response.status_code == 422


def test_unsupported_content_type(
    client: TestClient,
) -> None:
    response = client.post(
        "/v1/receipts/extract",
        content=b"not an image",
        headers={"Content-Type": "text/plain"},
    )

    assert response.status_code == 415


def test_mismatched_image_format(
    client: TestClient,
    png_bytes: bytes,
) -> None:
    response = client.post(
        "/v1/receipts/extract",
        content=png_bytes,
        headers={"Content-Type": "image/jpeg"},
    )

    assert response.status_code == 415


def test_corrupted_image(
    client: TestClient,
) -> None:
    response = client.post(
        "/v1/receipts/extract",
        content=b"invalid image data",
        headers={"Content-Type": "image/png"},
    )

    assert response.status_code == 422


def test_empty_image(client: TestClient) -> None:
    response = client.post(
        "/v1/receipts/extract",
        content=b"",
        headers={"Content-Type": "image/png"},
    )

    assert response.status_code == 400


def test_upload_size_limit(png_bytes: bytes) -> None:
    app = create_app(
        Settings(max_upload_bytes=32),
        engine_factory=lambda _: FakeEngine(),
    )

    with TestClient(app) as client:
        response = client.post(
            "/v1/receipts/extract",
            content=png_bytes,
            headers={"Content-Type": "image/png"},
        )

    assert response.status_code == 413


def test_image_pixel_limit(png_bytes: bytes) -> None:
    app = create_app(
        Settings(max_image_pixels=100),
        engine_factory=lambda _: FakeEngine(),
    )

    with TestClient(app) as client:
        response = client.post(
            "/v1/receipts/extract",
            content=png_bytes,
            headers={"Content-Type": "image/png"},
        )

    assert response.status_code == 413


def test_inference_error_is_sanitized(
    png_bytes: bytes,
) -> None:
    app = create_app(
        Settings(),
        engine_factory=lambda _: FailingEngine(),
    )

    with TestClient(app) as client:
        response = client.post(
            "/v1/receipts/extract",
            content=png_bytes,
            headers={"Content-Type": "image/png"},
        )

    assert response.status_code == 500
    assert response.json() == {"detail": "Inference failed"}


def test_request_ids_are_unique(
    client: TestClient,
) -> None:
    first = client.get("/health/live")
    second = client.get("/health/live")

    assert first.headers["X-Request-ID"] != second.headers["X-Request-ID"]
