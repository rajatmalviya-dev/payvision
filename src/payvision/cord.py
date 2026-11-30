"""CORD-v2 dataset configuration and annotation normalization."""

import json
import re
from decimal import Decimal

from payvision.schemas import ReceiptTotal

DATASET_ID = "naver-clova-ix/cord-v2"
DATASET_REVISION = "7f0115a4b758a71d6473b8d085751692da2fef98"

# Examples: 1000, 1,000, 1,000.50, 1000.50
COMMA_GROUPED_PATTERN = re.compile(
    r"(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)"
    r"(?:\.[0-9]{2})?"
)

# Examples: 1000, 1.000, 1.000,50, 1000,50
DOT_GROUPED_PATTERN = re.compile(
    r"(?:[0-9]+|[0-9]{1,3}(?:\.[0-9]{3})+)"
    r"(?:,[0-9]{2})?"
)

RUPIAH_PREFIX = re.compile(
    r"^Rp\.?\s*",
    flags=re.IGNORECASE,
)


class CordAnnotationError(ValueError):
    """Raised when a CORD annotation cannot be normalized."""


def normalize_total(raw: object) -> Decimal:
    """Normalize supported monetary formats in CORD-v2."""

    if not isinstance(raw, str):
        raise CordAnnotationError("Receipt total must be a string")

    value = RUPIAH_PREFIX.sub("", raw.strip(), count=1)

    if COMMA_GROUPED_PATTERN.fullmatch(value):
        canonical = value.replace(",", "")

    elif DOT_GROUPED_PATTERN.fullmatch(value):
        canonical = value.replace(".", "").replace(",", ".")

    else:
        raise CordAnnotationError(f"Unsupported receipt total format: {value!r}")

    # Remove redundant fractional zeros without rounding.
    if "." in canonical:
        canonical = canonical.rstrip("0").rstrip(".")

    return Decimal(canonical)


def parse_cord_total(ground_truth: str) -> ReceiptTotal:
    """Extract and validate a receipt total from a CORD annotation."""

    try:
        annotation = json.loads(ground_truth)
    except json.JSONDecodeError as exc:
        raise CordAnnotationError("Invalid annotation JSON") from exc

    if not isinstance(annotation, dict):
        raise CordAnnotationError("Annotation must be a JSON object")

    parsed = annotation.get("gt_parse")

    if not isinstance(parsed, dict):
        raise CordAnnotationError("Missing or invalid gt_parse")

    total = parsed.get("total")

    if not isinstance(total, dict):
        raise CordAnnotationError("Missing or invalid total object")

    if "total_price" not in total:
        raise CordAnnotationError("Missing total_price")

    return ReceiptTotal(total=normalize_total(total["total_price"]))
