"""Test subscription deployment policy without connecting to Azure."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "infra" / "preflight.py"

APPROVED_ID = "11111111-1111-4111-8111-111111111111"
OTHER_ID = "22222222-2222-4222-8222-222222222222"


def subscription(
    spending_limit: str = "On",
    state: str = "Enabled",
    subscription_id: str = APPROVED_ID,
) -> dict[str, object]:
    """Construct synthetic subscription metadata."""
    return {
        "subscriptionId": subscription_id,
        "state": state,
        "subscriptionPolicies": {
            "spendingLimit": spending_limit,
        },
    }


def run_preflight(
    payload: str,
    expected_id: str = APPROVED_ID,
) -> subprocess.CompletedProcess[str]:
    """Execute the real command-line validator."""
    return subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--subscription-id",
            expected_id,
        ],
        input=payload,
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )


def test_approved_subscription() -> None:
    result = run_preflight(json.dumps(subscription()))

    assert result.returncode == 0
    assert "PASS: Subscription metadata" in result.stdout
    assert "Manual deployment approval" in result.stdout
    assert not result.stderr


@pytest.mark.parametrize(
    ("payload", "message"),
    [
        (
            subscription(spending_limit="Off"),
            "Subscription spending limit is not On",
        ),
        (
            subscription(spending_limit="CurrentPeriodOff"),
            "Subscription spending limit is not On",
        ),
        (
            subscription(state="Disabled"),
            "Subscription is not enabled",
        ),
        (
            subscription(subscription_id=OTHER_ID),
            "Subscription ID does not match",
        ),
        (
            {"subscriptionId": APPROVED_ID, "state": "Enabled"},
            "Subscription policies are missing",
        ),
        (
            {},
            "Missing subscription ID",
        ),
        (
            [],
            "Subscription metadata must be a JSON object",
        ),
        (
            subscription(subscription_id="invalid"),
            "Invalid subscription ID in metadata",
        ),
    ],
)
def test_rejects_unsafe_subscription(
    payload: object,
    message: str,
) -> None:
    result = run_preflight(json.dumps(payload))

    assert result.returncode == 1
    assert message in result.stderr
    assert "PASS:" not in result.stdout


def test_rejects_invalid_json() -> None:
    result = run_preflight("not valid JSON")

    assert result.returncode == 1
    assert "BLOCKED:" in result.stderr
    assert "PASS:" not in result.stdout


def test_rejects_invalid_expected_subscription() -> None:
    result = run_preflight(
        json.dumps(subscription()),
        expected_id="invalid",
    )

    assert result.returncode == 1
    assert "Invalid expected subscription ID" in result.stderr
