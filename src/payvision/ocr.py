"""Traditional OCR baseline for receipt total extraction."""

import io
import re
import subprocess
from collections import defaultdict
from decimal import Decimal

from PIL import Image, ImageFilter, ImageOps

from payvision.cord import CordAnnotationError, normalize_total
from payvision.schemas import ReceiptTotal

TOTAL_LINE = re.compile(
    r"^(?P<label>grand\s*total|total\s*bayar|"
    r"jumlah\s*bayar|total\s*payment|total)\b"
    r"\s*:?\s*(?P<amount>.*)$",
    flags=re.IGNORECASE,
)


def preprocess_image(
    image: Image.Image,
    *,
    focus_total: bool = False,
) -> Image.Image:
    """Improve image readability for traditional OCR."""

    image = ImageOps.exif_transpose(image)

    if focus_total:
        width, height = image.size

        # Fixed heuristic: totals often appear near the bottom.
        image = image.crop(
            (
                int(width * 0.15),
                int(height * 0.45),
                int(width * 0.85),
                height,
            )
        )

    image = ImageOps.grayscale(image)
    image = ImageOps.autocontrast(image, cutoff=1)

    if image.width < 1200:
        scale = 1200 / image.width

        image = image.resize(
            (
                1200,
                int(image.height * scale),
            ),
            Image.Resampling.LANCZOS,
        )

    return image.filter(
        ImageFilter.UnsharpMask(
            radius=2,
            percent=150,
            threshold=3,
        )
    )


def recognize_text(
    image: Image.Image,
    *,
    psm: int = 11,
) -> str:
    """Run Tesseract with a bounded execution time."""

    buffer = io.BytesIO()
    image.save(buffer, format="PNG")

    result = subprocess.run(
        [
            "tesseract",
            "stdin",
            "stdout",
            "-l",
            "eng",
            "--psm",
            str(psm),
        ],
        input=buffer.getvalue(),
        capture_output=True,
        check=True,
        timeout=30,
    )

    return result.stdout.decode("utf-8", errors="replace")


def extract_total_from_text(
    text: str,
) -> ReceiptTotal | None:
    """Identify an unambiguous total from recognized text."""

    lines = [line.strip() for line in text.splitlines() if line.strip()]

    candidates: dict[int, set[Decimal]] = defaultdict(set)

    for index, line in enumerate(lines):
        match = TOTAL_LINE.fullmatch(line)

        if match is None:
            continue

        label = match.group("label").casefold()
        raw_amount = match.group("amount").strip()

        # OCR sometimes places the amount on the next line.
        if not raw_amount and index + 1 < len(lines):
            raw_amount = lines[index + 1]

        try:
            amount = normalize_total(raw_amount)
        except CordAnnotationError:
            continue

        # Explicit total labels outrank a generic "Total".
        priority = 1 if label == "total" else 2

        candidates[priority].add(amount)

    if not candidates:
        return None

    best_candidates = candidates[max(candidates)]

    # Abstain when equally ranked candidates disagree.
    if len(best_candidates) != 1:
        return None

    return ReceiptTotal(total=next(iter(best_candidates)))


def extract_receipt_total(
    image: Image.Image,
) -> ReceiptTotal | None:
    """Extract a receipt total using OCR and deterministic rules."""

    # First attempt: process the complete receipt.
    processed = preprocess_image(image)
    text = recognize_text(processed, psm=11)
    result = extract_total_from_text(text)

    if result is not None:
        return result

    # Fallback: focus on the likely total region.
    focused = preprocess_image(image, focus_total=True)
    text = recognize_text(focused, psm=6)

    return extract_total_from_text(text)
