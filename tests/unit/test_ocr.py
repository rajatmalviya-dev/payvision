from decimal import Decimal

import pytest
from PIL import Image

from payvision.ocr import (
    extract_total_from_text,
    preprocess_image,
)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Grand Total 1,591,600", "1591600"),
        ("TOTAL: 580,965", "580965"),
        ("Total Bayar Rp 48.000", "48000"),
        ("Jumlah Bayar 35.000,00", "35000"),
        ("Total\n334,000", "334000"),
        ("Total 0", "0"),
        (
            "Subtotal 50000\nGrand Total 55000\nCash 100000\nChange 45000",
            "55000",
        ),
        (
            "Total 50000\nGrand Total 55000",
            "55000",
        ),
        (
            "Total 50000\nTotal 50000",
            "50000",
        ),
    ],
)
def test_extract_valid_total(
    text: str,
    expected: str,
) -> None:
    result = extract_total_from_text(text)

    assert result is not None
    assert result.total == Decimal(expected)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "Ml. TM\nK\nmM",
        "Subtotal 50000",
        "Tax 5000",
        "Total -500",
        "Total 57,0000",
        "Total unknown",
        "Total 50000\nTotal 60000",
        "Grand Total 50000\nGrand Total 60000",
        "Total",
    ],
)
def test_abstain_on_invalid_total(text: str) -> None:
    assert extract_total_from_text(text) is None


def test_preprocess_image() -> None:
    image = Image.new("RGB", (800, 1200), "white")

    result = preprocess_image(image)

    assert result.mode == "L"
    assert result.width == 1200


def test_preprocess_focused_image() -> None:
    image = Image.new("RGB", (800, 1200), "white")

    result = preprocess_image(image, focus_total=True)

    assert result.mode == "L"
    assert result.width == 1200
    assert result.height < 1800
