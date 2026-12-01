"""Integrity verification for deployed model artifacts."""

import hashlib
import json
from pathlib import Path

from payvision.model_contract import (
    ADAPTER_SHA256,
    MODEL_ID,
    MODEL_REVISION,
    PROCESSOR_LONGEST_EDGE,
    PROMPT,
)


class ModelIntegrityError(RuntimeError):
    """Raised when a model artifact fails verification."""


def verify_file_sha256(
    path: Path,
    expected: str,
) -> None:
    """Verify a file without loading its contents into memory."""

    with path.open("rb") as file:
        actual = hashlib.file_digest(file, "sha256").hexdigest()

    if actual != expected:
        raise ModelIntegrityError(f"SHA-256 verification failed: {path.name}")


def verify_adapter(adapter_dir: Path) -> None:
    """Verify adapter weights and training metadata."""

    weights_path = adapter_dir / "adapter_model.safetensors"

    verify_file_sha256(weights_path, ADAPTER_SHA256)

    manifest_path = adapter_dir / "training_manifest.json"

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    expected_metadata = {
        "model": MODEL_ID,
        "model_revision": MODEL_REVISION,
        "prompt": PROMPT,
        "processor_longest_edge": PROCESSOR_LONGEST_EDGE,
        "split": "train",
    }

    for key, expected in expected_metadata.items():
        if manifest.get(key) != expected:
            raise ModelIntegrityError(f"Adapter manifest mismatch: {key}")
