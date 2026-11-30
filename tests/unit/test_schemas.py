from decimal import Decimal

import pytest
from pydantic import ValidationError

from payvision.schemas import ReceiptTotal


def test_valid_receipt_total() -> None:
    receipt = ReceiptTotal(total=Decimal("125.50"))

    assert receipt.total == Decimal("125.50")


def test_zero_total_is_valid() -> None:
    receipt = ReceiptTotal(total=Decimal("0.00"))

    assert receipt.total == Decimal("0.00")


@pytest.mark.parametrize(
    "invalid_total",
    ["-10.00", "NaN", "Infinity", "unknown", None],
)
def test_invalid_total_is_rejected(invalid_total: str | None) -> None:
    with pytest.raises(ValidationError):
        ReceiptTotal.model_validate({"total": invalid_total})


def test_unexpected_fields_are_rejected() -> None:
    with pytest.raises(ValidationError):
        ReceiptTotal.model_validate({"total": "125.50", "unexpected_field": "value"})


def test_missing_total_is_rejected() -> None:
    with pytest.raises(ValidationError):
        ReceiptTotal.model_validate({})


def test_json_output_preserves_decimal() -> None:
    receipt = ReceiptTotal(total=Decimal("125.50"))

    assert receipt.model_dump(mode="json") == {"total": "125.50"}
