"""Deterministic decision policy for receipt extraction."""

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict

from payvision.schemas import ReceiptTotal

InferenceMode = Literal["standard", "agreement_checked"]

DecisionStatus = Literal["candidate", "review_required"]

DecisionReason = Literal[
    "single_model_prediction",
    "model_agreement",
    "primary_prediction_unavailable",
    "secondary_prediction_unavailable",
    "model_disagreement",
]


class ExtractionDecision(BaseModel):
    """Result of applying the receipt extraction policy."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
    )

    mode: InferenceMode
    status: DecisionStatus
    total: Decimal | None
    reason: DecisionReason


def decide_extraction(
    *,
    mode: InferenceMode,
    primary: ReceiptTotal | None,
    secondary: ReceiptTotal | None = None,
) -> ExtractionDecision:
    """Return a candidate amount or require human review."""

    if primary is None:
        return ExtractionDecision(
            mode=mode,
            status="review_required",
            total=None,
            reason="primary_prediction_unavailable",
        )

    if mode == "standard":
        return ExtractionDecision(
            mode=mode,
            status="candidate",
            total=primary.total,
            reason="single_model_prediction",
        )

    if secondary is None:
        return ExtractionDecision(
            mode=mode,
            status="review_required",
            total=None,
            reason="secondary_prediction_unavailable",
        )

    if primary.total != secondary.total:
        return ExtractionDecision(
            mode=mode,
            status="review_required",
            total=None,
            reason="model_disagreement",
        )

    return ExtractionDecision(
        mode=mode,
        status="candidate",
        total=primary.total,
        reason="model_agreement",
    )
