"""Regression tests for model output contracts."""

from decimal import Decimal

import pytest

from payvision.model_contract import (
    parse_prediction,
    parse_simple_prediction,
)


@pytest.mark.parametrize(
    ("response", "expected"),
    [
        ('{"total": "59400"}', "59400"),
        ('{"total": "0"}', "0"),
        ('{"total": "100.25"}', "100.25"),
    ],
)
def test_valid_structured_prediction(
    response: str,
    expected: str,
) -> None:
    prediction, status = parse_prediction(response)

    assert prediction is not None
    assert prediction.total == Decimal(expected)
    assert status == "VALID"


@pytest.mark.parametrize(
    ("response", "expected_status"),
    [
        ('{"total": null}', "ABSTAINED"),
        ("580,965.", "INVALID_JSON"),
        ('{"total": 59400}', "INVALID_AMOUNT"),
        ('{"total": "-100"}', "INVALID_AMOUNT"),
        ('{"total": "NaN"}', "INVALID_AMOUNT"),
        ('{"total": "59,400"}', "INVALID_AMOUNT"),
        ('{"total": "100.123"}', "INVALID_AMOUNT"),
        ('{"subtotal": "59400"}', "INVALID_SCHEMA"),
        ('{"total": "100", "tax": "20"}', "INVALID_SCHEMA"),
        ("[]", "INVALID_SCHEMA"),
    ],
)
def test_invalid_structured_prediction(
    response: str,
    expected_status: str,
) -> None:
    prediction, status = parse_prediction(response)

    assert prediction is None
    assert status == expected_status


@pytest.mark.parametrize(
    ("response", "expected"),
    [
        ("580,965.", "580965"),
        ("59.400", "59400"),
        ("Rp 72,000", "72000"),
        ("100.25", "100.25"),
        ("0", "0"),
    ],
)
def test_valid_simple_prediction(
    response: str,
    expected: str,
) -> None:
    prediction, status = parse_simple_prediction(response)

    assert prediction is not None
    assert prediction.total == Decimal(expected)
    assert status == "VALID"


def test_simple_prediction_abstention() -> None:
    prediction, status = parse_simple_prediction("UNKNOWN")

    assert prediction is None
    assert status == "ABSTAINED"


@pytest.mark.parametrize(
    "response",
    [
        "The total is 59400",
        "59,400 or 60,000",
        "-100",
        "",
    ],
)
def test_invalid_simple_prediction(response: str) -> None:
    prediction, status = parse_simple_prediction(response)

    assert prediction is None
    assert status == "INVALID_AMOUNT"
