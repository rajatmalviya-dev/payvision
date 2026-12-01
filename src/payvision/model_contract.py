"""Frozen model configuration and prediction parsing."""

import json
import re

from payvision.cord import CordAnnotationError, normalize_total
from payvision.schemas import ReceiptTotal

MODEL_ID = "HuggingFaceTB/SmolVLM-500M-Instruct"

MODEL_REVISION = "753c1752602b5e739af7a7fa6947a635051897a3"

ADAPTER_SHA256 = "dc0492f993eb0b96e5a4ce753a61ee54d73b8282aa795cc36c40d4daaba09a36"

PROCESSOR_LONGEST_EDGE = 1536
MAX_NEW_TOKENS = 48

PROMPT = (
    "Read the receipt image and extract the final grand total. "
    "Do not return the subtotal, tax, cash tendered or change. "
    "Return only a JSON object with one key named total. "
    "The total must be a string containing digits and an optional "
    "decimal point, without currency symbols or thousands separators. "
    'If the total cannot be read, return {"total": null}. '
    "Do not guess or provide explanations."
)

SIMPLE_PROMPT = (
    "What is the final grand total on this receipt? "
    "Return only the monetary amount, not the subtotal, "
    "tax, cash tendered or change. "
    "If unreadable, return UNKNOWN."
)

CANONICAL_AMOUNT = re.compile(r"[0-9]+(?:\.[0-9]{1,2})?")


def parse_prediction(
    text: str,
) -> tuple[ReceiptTotal | None, str]:
    """Validate the fine-tuned model's structured output."""

    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        return None, "INVALID_JSON"

    if not isinstance(payload, dict) or set(payload) != {"total"}:
        return None, "INVALID_SCHEMA"

    value = payload["total"]

    if value is None:
        return None, "ABSTAINED"

    if not isinstance(value, str):
        return None, "INVALID_AMOUNT"

    if CANONICAL_AMOUNT.fullmatch(value) is None:
        return None, "INVALID_AMOUNT"

    return ReceiptTotal.model_validate(payload), "VALID"


def parse_simple_prediction(
    response: str,
) -> tuple[ReceiptTotal | None, str]:
    """Normalize the pretrained model's plain-text output."""

    value = response.strip()

    if value.upper() == "UNKNOWN":
        return None, "ABSTAINED"

    value = value.removesuffix(".")

    try:
        amount = normalize_total(value)
    except CordAnnotationError:
        return None, "INVALID_AMOUNT"

    return ReceiptTotal(total=amount), "VALID"
