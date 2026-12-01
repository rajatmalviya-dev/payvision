"""Bounded image ingestion and validation."""

import io

import anyio
from fastapi import HTTPException, Request
from PIL import Image, UnidentifiedImageError
from starlette.requests import ClientDisconnect

from payvision.config import Settings

SUPPORTED_TYPES = {
    "image/jpeg": "JPEG",
    "image/png": "PNG",
}


async def read_image_body(
    request: Request,
    settings: Settings,
) -> tuple[bytes, str]:
    """Read an image without accepting an unbounded body."""

    content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()

    if content_type not in SUPPORTED_TYPES:
        raise HTTPException(
            status_code=415,
            detail="Only JPEG and PNG images are supported",
        )

    content_length = request.headers.get("content-length")

    if content_length is not None:
        try:
            declared_size = int(content_length)
        except ValueError as exc:
            raise HTTPException(
                status_code=400,
                detail="Invalid Content-Length",
            ) from exc

        if declared_size < 0:
            raise HTTPException(
                status_code=400,
                detail="Invalid Content-Length",
            )

        if declared_size > settings.max_upload_bytes:
            raise HTTPException(
                status_code=413,
                detail="Image exceeds upload size limit",
            )

    data = bytearray()

    try:
        with anyio.fail_after(settings.upload_timeout_seconds):
            async for chunk in request.stream():
                if len(data) + len(chunk) > settings.max_upload_bytes:
                    raise HTTPException(
                        status_code=413,
                        detail="Image exceeds upload size limit",
                    )

                data.extend(chunk)

    except TimeoutError as exc:
        raise HTTPException(
            status_code=408,
            detail="Image upload timed out",
        ) from exc

    except ClientDisconnect as exc:
        raise HTTPException(
            status_code=400,
            detail="Image upload interrupted",
        ) from exc

    if not data:
        raise HTTPException(
            status_code=400,
            detail="Empty image body",
        )

    return bytes(data), content_type


def decode_image(
    data: bytes,
    content_type: str,
    settings: Settings,
) -> Image.Image:
    """Validate image contents before model inference."""

    try:
        with Image.open(io.BytesIO(data)) as image:
            if image.format != SUPPORTED_TYPES[content_type]:
                raise HTTPException(
                    status_code=415,
                    detail="Image format does not match Content-Type",
                )

            width, height = image.size

            if width * height > settings.max_image_pixels:
                raise HTTPException(
                    status_code=413,
                    detail="Image exceeds pixel limit",
                )

            if getattr(image, "n_frames", 1) != 1:
                raise HTTPException(
                    status_code=422,
                    detail="Animated images are not supported",
                )

            image.verify()

        # Pillow requires reopening after verify().
        with Image.open(io.BytesIO(data)) as image:
            return image.convert("RGB")

    except Image.DecompressionBombError as exc:
        raise HTTPException(
            status_code=413,
            detail="Image dimensions exceed safe limits",
        ) from exc

    except (
        UnidentifiedImageError,
        OSError,
        ValueError,
        SyntaxError,
    ) as exc:
        raise HTTPException(
            status_code=422,
            detail="Invalid or corrupted image",
        ) from exc
