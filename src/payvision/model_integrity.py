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
from payvision.release_contract import (
    RELEASE_FILE_COUNT,
    RELEASE_FILES,
    RELEASE_ID,
    RELEASE_MANIFEST_SHA256,
    RELEASE_SCHEMA_VERSION,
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


def verify_model_release(release_dir: Path) -> None:
    """Verify the complete approved model release before loading."""

    if release_dir.is_symlink() or not release_dir.is_dir():
        raise ModelIntegrityError("Invalid model release directory")

    expected_files = set(RELEASE_FILES) | {"release-manifest.json"}
    expected_dirs = {"base-model", "adapter"}

    actual_files: set[str] = set()
    actual_dirs: set[str] = set()

    for path in release_dir.rglob("*"):
        relative = path.relative_to(release_dir).as_posix()

        if path.is_symlink():
            raise ModelIntegrityError(f"Symbolic link prohibited: {relative}")

        if path.is_dir():
            actual_dirs.add(relative)
        elif path.is_file():
            actual_files.add(relative)
        else:
            raise ModelIntegrityError(f"Unsupported artifact type: {relative}")

    if actual_dirs != expected_dirs:
        raise ModelIntegrityError("Unexpected model release directory structure")

    if actual_files != expected_files:
        missing = sorted(expected_files - actual_files)
        unexpected = sorted(actual_files - expected_files)

        raise ModelIntegrityError(
            f"Release inventory mismatch: missing={missing}, unexpected={unexpected}"
        )

    manifest_path = release_dir / "release-manifest.json"
    manifest_bytes = manifest_path.read_bytes()

    manifest_digest = hashlib.sha256(manifest_bytes).hexdigest()

    if manifest_digest != RELEASE_MANIFEST_SHA256:
        raise ModelIntegrityError("Trusted release manifest checksum mismatch")

    manifest = json.loads(manifest_bytes)

    if not isinstance(manifest, dict):
        raise ModelIntegrityError("Invalid release manifest")

    if manifest.get("release_id") != RELEASE_ID:
        raise ModelIntegrityError("Release identity mismatch")

    if manifest.get("schema_version") != RELEASE_SCHEMA_VERSION:
        raise ModelIntegrityError("Release schema version mismatch")

    files = manifest.get("files")

    if not isinstance(files, dict):
        raise ModelIntegrityError("Invalid release file manifest")

    if len(files) != RELEASE_FILE_COUNT or set(files) != set(RELEASE_FILES):
        raise ModelIntegrityError("Release manifest file inventory mismatch")

    for relative_path in RELEASE_FILES:
        expected_digest = files[relative_path]

        if not isinstance(expected_digest, str) or len(expected_digest) != 64:
            raise ModelIntegrityError(f"Invalid checksum: {relative_path}")

        verify_file_sha256(
            release_dir / relative_path,
            expected_digest,
        )

    verify_adapter(release_dir / "adapter")
