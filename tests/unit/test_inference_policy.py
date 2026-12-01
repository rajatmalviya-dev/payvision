"""Unit tests for the deterministic extraction policy."""

from decimal import Decimal

import pytest

from payvision.inference_policy import (
    decide_extraction,
)
from payvision.schemas import ReceiptTotal


def receipt(amount: str) -> ReceiptTotal:
    return ReceiptTotal(total=Decimal(amount))


def test_standard_returns_primary_prediction() -> None:
    decision = decide_extraction(
        mode="standard",
        primary=receipt("59400"),
    )

    assert decision.status == "candidate"
    assert decision.total == Decimal("59400")
    assert decision.reason == "single_model_prediction"


def test_standard_requires_review_without_prediction() -> None:
    decision = decide_extraction(
        mode="standard",
        primary=None,
    )

    assert decision.status == "review_required"
    assert decision.total is None
    assert decision.reason == "primary_prediction_unavailable"


def test_agreement_accepts_matching_predictions() -> None:
    decision = decide_extraction(
        mode="agreement_checked",
        primary=receipt("59400"),
        secondary=receipt("59400"),
    )

    assert decision.status == "candidate"
    assert decision.total == Decimal("59400")
    assert decision.reason == "model_agreement"


def test_agreement_uses_numeric_equality() -> None:
    decision = decide_extraction(
        mode="agreement_checked",
        primary=receipt("59400.00"),
        secondary=receipt("59400"),
    )

    assert decision.status == "candidate"
    assert decision.total == Decimal("59400")


@pytest.mark.parametrize(
    ("primary", "secondary"),
    [
        ("59400", "9940"),
        ("72000", "72"),
        ("80500", "19500"),
        ("100.01", "100.02"),
        ("0", "60000"),
    ],
)
def test_disagreement_requires_review(
    primary: str,
    secondary: str,
) -> None:
    decision = decide_extraction(
        mode="agreement_checked",
        primary=receipt(primary),
        secondary=receipt(secondary),
    )

    assert decision.status == "review_required"
    assert decision.total is None
    assert decision.reason == "model_disagreement"


def test_agreement_requires_primary_prediction() -> None:
    decision = decide_extraction(
        mode="agreement_checked",
        primary=None,
        secondary=receipt("59400"),
    )

    assert decision.status == "review_required"
    assert decision.total is None
    assert decision.reason == "primary_prediction_unavailable"


def test_agreement_requires_secondary_prediction() -> None:
    decision = decide_extraction(
        mode="agreement_checked",
        primary=receipt("59400"),
        secondary=None,
    )

    assert decision.status == "review_required"
    assert decision.total is None
    assert decision.reason == "secondary_prediction_unavailable"


def test_both_predictions_unavailable() -> None:
    decision = decide_extraction(
        mode="agreement_checked",
        primary=None,
        secondary=None,
    )

    assert decision.status == "review_required"
    assert decision.total is None


def test_zero_amount_is_valid() -> None:
    decision = decide_extraction(
        mode="agreement_checked",
        primary=receipt("0"),
        secondary=receipt("0.00"),
    )

    assert decision.status == "candidate"
    assert decision.total == Decimal("0")


def test_standard_does_not_depend_on_secondary() -> None:
    decision = decide_extraction(
        mode="standard",
        primary=receipt("59400"),
        secondary=receipt("9940"),
    )

    assert decision.status == "candidate"
    assert decision.total == Decimal("59400")


def test_monetary_amount_serializes_as_string() -> None:
    decision = decide_extraction(
        mode="standard",
        primary=receipt("59400.25"),
    )

    payload = decision.model_dump(mode="json")

    assert payload["total"] == "59400.25"
