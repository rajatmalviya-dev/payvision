"""Validate Azure subscription metadata before an approved deployment."""

import argparse
import json
import sys
from uuid import UUID


def validate_subscription(
    payload: object,
    expected_subscription_id: str,
) -> None:
    """Reject subscriptions that violate the current deployment policy."""
    try:
        expected_id = UUID(expected_subscription_id)
    except ValueError as exc:
        raise ValueError("Invalid expected subscription ID") from exc

    if not isinstance(payload, dict):
        raise ValueError("Subscription metadata must be a JSON object")

    actual_id = payload.get("subscriptionId")

    if not isinstance(actual_id, str):
        raise ValueError("Missing subscription ID")

    try:
        subscription_id = UUID(actual_id)
    except ValueError as exc:
        raise ValueError("Invalid subscription ID in metadata") from exc

    if subscription_id != expected_id:
        raise ValueError("Subscription ID does not match approved target")

    if payload.get("state") != "Enabled":
        raise ValueError("Subscription is not enabled")

    policies = payload.get("subscriptionPolicies")

    if not isinstance(policies, dict):
        raise ValueError("Subscription policies are missing")

    if policies.get("spendingLimit") != "On":
        raise ValueError("Subscription spending limit is not On")


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate Azure subscription metadata from stdin.")

    parser.add_argument(
        "--subscription-id",
        required=True,
        help="Explicitly approved Azure subscription ID.",
    )

    args = parser.parse_args()

    try:
        payload = json.load(sys.stdin)
        validate_subscription(payload, args.subscription_id)
    except ValueError as exc:
        print(f"BLOCKED: {exc}", file=sys.stderr)
        return 1

    print("PASS: Subscription ID matches approved target")
    print("PASS: Subscription is enabled")
    print("PASS: Subscription spending limit is On")
    print("PASS: Subscription metadata satisfies local policy")
    print("Manual deployment approval is still required.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
