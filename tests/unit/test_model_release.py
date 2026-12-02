"""Tests for trusted model release integrity."""

import hashlib
import json
from pathlib import Path

import pytest

from payvision import model_integrity
from payvision.config import Settings
from payvision.model_contract import (
    MODEL_ID,
    MODEL_REVISION,
    PROCESSOR_LONGEST_EDGE,
    PROMPT,
)
from payvision.model_integrity import (
    ModelIntegrityError,
    verify_model_release,
)
from payvision.release_contract import (
    RELEASE_FILE_COUNT,
    RELEASE_FILES,
    RELEASE_ID,
    RELEASE_MANIFEST_SHA256,
    RELEASE_SCHEMA_VERSION,
)


def digest(content: bytes) -> str:
    """Return a SHA-256 digest."""

    return hashlib.sha256(content).hexdigest()


@pytest.fixture
def release_dir(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Path:
    """Create a small synthetic release for integrity testing."""

    root = tmp_path / RELEASE_ID

    for relative in RELEASE_FILES:
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(relative.encode())

    adapter_manifest = {
        "model": MODEL_ID,
        "model_revision": MODEL_REVISION,
        "prompt": PROMPT,
        "processor_longest_edge": PROCESSOR_LONGEST_EDGE,
        "split": "train",
    }

    (root / "adapter/training_manifest.json").write_text(
        json.dumps(adapter_manifest),
        encoding="utf-8",
    )

    adapter_weights = (root / "adapter/adapter_model.safetensors").read_bytes()

    monkeypatch.setattr(
        model_integrity,
        "ADAPTER_SHA256",
        digest(adapter_weights),
    )

    manifest = {
        "release_id": RELEASE_ID,
        "schema_version": RELEASE_SCHEMA_VERSION,
        "files": {relative: digest((root / relative).read_bytes()) for relative in RELEASE_FILES},
    }

    manifest_bytes = json.dumps(
        manifest,
        sort_keys=True,
    ).encode()

    (root / "release-manifest.json").write_bytes(manifest_bytes)

    monkeypatch.setattr(
        model_integrity,
        "RELEASE_MANIFEST_SHA256",
        digest(manifest_bytes),
    )

    return root


def test_approved_release_contract() -> None:
    """Check that the documented release matches the trust anchor."""

    project_root = Path(__file__).resolve().parents[2]

    path = project_root / "docs/model-releases" / RELEASE_ID / "release-manifest.json"

    content = path.read_bytes()
    manifest = json.loads(content)

    assert digest(content) == RELEASE_MANIFEST_SHA256
    assert manifest["release_id"] == RELEASE_ID
    assert manifest["schema_version"] == RELEASE_SCHEMA_VERSION
    assert len(manifest["files"]) == RELEASE_FILE_COUNT
    assert set(manifest["files"]) == set(RELEASE_FILES)


def test_valid_release(release_dir: Path) -> None:
    verify_model_release(release_dir)


@pytest.mark.parametrize(
    "relative",
    [
        "base-model/model.safetensors",
        "base-model/tokenizer.json",
        "base-model/config.json",
        "adapter/adapter_model.safetensors",
        "adapter/adapter_config.json",
        "adapter/training_manifest.json",
    ],
)
def test_modified_artifact_rejected(
    release_dir: Path,
    relative: str,
) -> None:
    (release_dir / relative).write_bytes(b"modified")

    with pytest.raises(
        ModelIntegrityError,
        match="SHA-256 verification failed",
    ):
        verify_model_release(release_dir)


def test_modified_manifest_rejected(
    release_dir: Path,
) -> None:
    path = release_dir / "release-manifest.json"
    path.write_bytes(path.read_bytes() + b"\n")

    with pytest.raises(
        ModelIntegrityError,
        match="Trusted release manifest checksum mismatch",
    ):
        verify_model_release(release_dir)


def test_modified_file_and_manifest_rejected(
    release_dir: Path,
) -> None:
    relative = "base-model/model.safetensors"

    content = b"replacement model weights"

    (release_dir / relative).write_bytes(content)

    path = release_dir / "release-manifest.json"

    manifest = json.loads(path.read_bytes())
    manifest["files"][relative] = digest(content)

    path.write_text(
        json.dumps(manifest),
        encoding="utf-8",
    )

    with pytest.raises(
        ModelIntegrityError,
        match="Trusted release manifest checksum mismatch",
    ):
        verify_model_release(release_dir)


def test_missing_artifact_rejected(
    release_dir: Path,
) -> None:
    (release_dir / "base-model/tokenizer.json").unlink()

    with pytest.raises(
        ModelIntegrityError,
        match="Release inventory mismatch",
    ):
        verify_model_release(release_dir)


def test_unexpected_artifact_rejected(
    release_dir: Path,
) -> None:
    (release_dir / "base-model/chat_template.jinja").write_text(
        "unexpected template",
        encoding="utf-8",
    )

    with pytest.raises(
        ModelIntegrityError,
        match="Release inventory mismatch",
    ):
        verify_model_release(release_dir)


def test_symbolic_link_rejected(
    release_dir: Path,
    tmp_path: Path,
) -> None:
    target = tmp_path / "external-tokenizer.json"
    target.write_bytes(b"external file")

    path = release_dir / "base-model/tokenizer.json"
    path.unlink()
    path.symlink_to(target)

    with pytest.raises(
        ModelIntegrityError,
        match="Symbolic link prohibited",
    ):
        verify_model_release(release_dir)


def test_missing_release_directory_rejected(
    tmp_path: Path,
) -> None:
    with pytest.raises(
        ModelIntegrityError,
        match="Invalid model release directory",
    ):
        verify_model_release(tmp_path / "missing")


def test_release_directory_configuration(
    tmp_path: Path,
) -> None:
    settings = Settings(release_dir=tmp_path)

    assert settings.release_dir == tmp_path
