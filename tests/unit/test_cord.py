import json
from decimal import Decimal

import pytest

from payvision.cord import (
    CordAnnotationError,
    normalize_total,
    parse_cord_total,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("1,591,600", "1591600"),
        ("580,965", "580965"),
        ("334,000", "334000"),
        ("1000", "1000"),
        ("0", "0"),
        (" 1,000 ", "1000"),
        ("48.000", "48000"),
        ("3.600.000", "3600000"),
        ("Rp 16.500", "16500"),
        ("Rp 30,000", "30000"),
        ("226,500.00", "226500"),
        ("35.000,00", "35000"),
        ("Rp 1000", "1000"),
        ("Rp. 50.000", "50000"),
        ("1.000", "1000"),
        ("12,50", "12.5"),
        ("12.50", "12.5"),
        ("1,234.56", "1234.56"),
        ("1.234,56", "1234.56"),
        ("0.00", "0"),
        ("0,00", "0"),
    ],
)
def test_normalize_valid_total(
    raw: str,
    expected: str,
) -> None:
    result = normalize_total(raw)

    assert result == Decimal(expected)
    assert str(result) == expected


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "NaN",
        "Infinity",
        "-45",
        "1,,000",
        "1,2,3",
        "1.2.3",
        "1,00,000",
        "12.3456",
        "1e3",
        "$1000",
        "Rp",
        None,
        1000,
        True,
    ],
)
def test_reject_unsupported_total(raw: object) -> None:
    with pytest.raises(CordAnnotationError):
        normalize_total(raw)


def test_parse_cord_receipt() -> None:
    annotation = json.dumps(
        {
            "gt_parse": {
                "sub_total": {
                    "subtotal_price": "1,346,000",
                    "service_price": "100,950",
                    "tax_price": "144,695",
                    "etc": "-45",
                },
                "total": {
                    "total_price": "1,591,600",
                },
            }
        }
    )

    result = parse_cord_total(annotation)

    assert result.total == Decimal("1591600")
    assert result.model_dump(mode="json") == {"total": "1591600"}


@pytest.mark.parametrize(
    "annotation",
    [
        "not valid JSON",
        "null",
        "[]",
        "{}",
        '{"gt_parse": null}',
        '{"gt_parse": {}}',
        '{"gt_parse": {"total": null}}',
        '{"gt_parse": {"total": {}}}',
        '{"gt_parse": {"total": {"total_price": "-100"}}}',
    ],
)
def test_reject_invalid_annotation(annotation: str) -> None:
    with pytest.raises(CordAnnotationError):
        parse_cord_total(annotation)
