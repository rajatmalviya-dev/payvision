"""Create a verified, versioned PayVision model release."""

import hashlib
import json
import shutil
import tempfile
from pathlib import Path

from huggingface_hub import HfApi, snapshot_download

from payvision.model_contract import (
    ADAPTER_SHA256,
    MODEL_ID,
    MODEL_REVISION,
)
from payvision.model_integrity import verify_adapter

PROJECT_ROOT = Path(__file__).resolve().parents[1]

RELEASE_ID = "payvision-v1"

BASE_WEIGHTS_SHA256 = "d05b567eeaf534e83d375551f068ed57b5f52d37c657197f644af5ef9db091a2"

DATASET_ID = "naver-clova-ix/cord-v2"

DATASET_REVISION = "7f0115a4b758a71d6473b8d085751692da2fef98"

BASE_FILES = (
    "added_tokens.json",
    "chat_template.json",
    "config.json",
    "generation_config.json",
    "merges.txt",
    "model.safetensors",
    "preprocessor_config.json",
    "processor_config.json",
    "special_tokens_map.json",
    "tokenizer.json",
    "tokenizer_config.json",
    "vocab.json",
)

ADAPTER_FILES = (
    "adapter_config.json",
    "adapter_model.safetensors",
    "training_manifest.json",
)


def sha256_file(path: Path) -> str:
    """Calculate a streaming SHA-256 checksum."""

    with path.open("rb") as file:
        return hashlib.file_digest(
            file,
            "sha256",
        ).hexdigest()


def git_blob_sha1(path: Path) -> str:
    """Calculate a Git blob ID for a regular upstream file."""

    content = path.read_bytes()

    header = f"blob {len(content)}\0".encode()

    return hashlib.sha1(
        header + content,
        usedforsecurity=False,
    ).hexdigest()


def main() -> None:
    """Package the approved model files."""

    adapter_dir = PROJECT_ROOT / "artifacts" / "smolvlm-lora-v1"

    release_dir = PROJECT_ROOT / "artifacts" / "releases" / RELEASE_ID

    if release_dir.exists():
        raise FileExistsError(f"Release already exists: {release_dir}")

    verify_adapter(adapter_dir)

    print("PASS: Source adapter verified")

    snapshot = Path(
        snapshot_download(
            repo_id=MODEL_ID,
            revision=MODEL_REVISION,
            local_files_only=True,
        )
    )

    print("Base model snapshot:", snapshot)

    info = HfApi().model_info(
        repo_id=MODEL_ID,
        revision=MODEL_REVISION,
        files_metadata=True,
    )

    if info.sha != MODEL_REVISION:
        raise RuntimeError("Upstream revision mismatch")

    if info.card_data is None or info.card_data.get("license") != "apache-2.0":
        raise RuntimeError("Unexpected model licence metadata")

    upstream_files = {item.rfilename: item for item in info.siblings or []}

    release_dir.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    checksums: dict[str, str] = {}

    with tempfile.TemporaryDirectory(
        prefix=".staging-",
        dir=release_dir.parent,
    ) as temporary_dir:
        staging = Path(temporary_dir) / RELEASE_ID

        base_target = staging / "base-model"
        adapter_target = staging / "adapter"

        base_target.mkdir(parents=True)
        adapter_target.mkdir()

        print("\nVerifying foundation model files:")

        for name in BASE_FILES:
            source = snapshot / name
            destination = base_target / name

            upstream = upstream_files.get(name)

            if upstream is None:
                raise RuntimeError(f"File absent from pinned revision: {name}")

            shutil.copyfile(source, destination)
            destination.chmod(0o644)

            if upstream.size is not None and destination.stat().st_size != upstream.size:
                raise RuntimeError(f"Upstream file size mismatch: {name}")

            digest = sha256_file(destination)

            if upstream.lfs is not None:
                if digest != upstream.lfs.sha256:
                    raise RuntimeError(f"Upstream LFS checksum mismatch: {name}")
            else:
                if upstream.blob_id is None or git_blob_sha1(destination) != upstream.blob_id:
                    raise RuntimeError(f"Upstream Git blob mismatch: {name}")

            if name == "model.safetensors" and digest != BASE_WEIGHTS_SHA256:
                raise RuntimeError("Approved base weights checksum mismatch")

            checksums[f"base-model/{name}"] = digest

            print(f"PASS: {name}")

        print("\nVerifying adapter files:")

        for name in ADAPTER_FILES:
            source = adapter_dir / name
            destination = adapter_target / name

            shutil.copyfile(source, destination)
            destination.chmod(0o644)

            digest = sha256_file(destination)

            checksums[f"adapter/{name}"] = digest

            print(f"PACKAGED: {name}")

        verify_adapter(adapter_target)

        manifest = {
            "schema_version": 1,
            "release_id": RELEASE_ID,
            "base_model": {
                "repo_id": MODEL_ID,
                "revision": MODEL_REVISION,
                "license": "Apache-2.0",
                "weights_sha256": BASE_WEIGHTS_SHA256,
            },
            "adapter": {
                "version": "smolvlm-lora-v1",
                "weights_sha256": ADAPTER_SHA256,
            },
            "training_dataset": {
                "repo_id": DATASET_ID,
                "revision": DATASET_REVISION,
                "license": "CC-BY-4.0",
            },
            "files": checksums,
        }

        manifest_path = staging / "release-manifest.json"

        manifest_path.write_text(
            json.dumps(
                manifest,
                indent=2,
                sort_keys=True,
            )
            + "\n",
            encoding="utf-8",
        )

        # Publish the candidate only after all checks pass.
        staging.rename(release_dir)

    print("\nUpstream documentation files:")

    for name in sorted(upstream_files):
        if name.lower().startswith(("readme", "license", "notice", "copying")):
            print(name)

    print("\nPASS: Model release candidate created")
    print("Release:", release_dir)
    print("Verified artifact entries:", len(checksums))


if __name__ == "__main__":
    main()
