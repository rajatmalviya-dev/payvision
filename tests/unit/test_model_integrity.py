"""Tests for model artifact integrity verification."""

import hashlib
from pathlib import Path

import pytest

from payvision.model_integrity import (
    ModelIntegrityError,
    verify_file_sha256,
)


def test_valid_fingerprint(tmp_path: Path) -> None:
    artifact = tmp_path / "model.safetensors"

    content = b"example model artifact"

    artifact.write_bytes(content)

    expected = hashlib.sha256(content).hexdigest()

    verify_file_sha256(artifact, expected)


def test_modified_artifact_is_rejected(
    tmp_path: Path,
) -> None:
    artifact = tmp_path / "model.safetensors"

    artifact.write_bytes(b"original weights")

    expected = hashlib.sha256(b"original weights").hexdigest()

    artifact.write_bytes(b"modified weights")

    with pytest.raises(ModelIntegrityError):
        verify_file_sha256(artifact, expected)


def test_missing_artifact_is_rejected(
    tmp_path: Path,
) -> None:
    artifact = tmp_path / "missing.safetensors"

    with pytest.raises(FileNotFoundError):
        verify_file_sha256(artifact, "0" * 64)


def test_empty_artifact_has_different_fingerprint(
    tmp_path: Path,
) -> None:
    artifact = tmp_path / "empty.safetensors"

    artifact.write_bytes(b"")

    with pytest.raises(ModelIntegrityError):
        verify_file_sha256(artifact, "0" * 64)
