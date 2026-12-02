
# PayVision — Model Release Engineering

## 1. Overview

PayVision separates model development from deployment
through a versioned, integrity-verified model release.

The deployment image contains the application, locked CPU
dependencies, foundation model, LoRA adapter and model
provenance documentation.

The release does not require external model downloads or
host-mounted model artifacts during inference.

## 2. Release Identity

| Attribute | Value |
|---|---|
| Release ID | payvision-v1 |
| Manifest schema | 1 |
| Foundation model | HuggingFaceTB/SmolVLM-500M-Instruct |
| Adapter | smolvlm-lora-v1 |
| Training dataset | naver-clova-ix/cord-v2 |
| Verified artifacts | 15 |
| Release bundle size | 976 MiB |
| Serialization format | Safetensors |

Foundation model revision:

`753c1752602b5e739af7a7fa6947a635051897a3`

Training dataset revision:

`7f0115a4b758a71d6473b8d085751692da2fef98`

Trusted release manifest SHA-256:

`a29adff8034910ed6ac66736421023da58595c6290fa53e375381bf42aab8fce`

The approved manifest is available in
[release-manifest.json](model-releases/payvision-v1/release-manifest.json).

## 3. Model Release Lifecycle

```mermaid
flowchart TD
    A[Pinned foundation model] --> C[Release packaging]
    B[Fine-tuned LoRA adapter] --> C
    C --> D[Artifact checksum verification]
    D --> E[Trusted release manifest]
    E --> F[Self-contained Docker image]
    F --> G[Build-time integrity verification]
    G --> H[Startup integrity verification]
    H --> I[Network-isolated inference tests]
    I --> J[SBOM and vulnerability assessment]
    J --> K[Release approval review]
    K --> L[Planned cloud deployment]
```

## 4. Artifact Integrity Controls

The release verification implementation checks:

- Approved release manifest SHA-256.
- Release identity and schema version.
- Expected artifact inventory.
- SHA-256 checksums of all 15 model artifacts.
- Foundation model and adapter provenance.
- Adapter training contract.
- Missing and unexpected files.
- Symbolic links.

An invalid configured release is rejected rather than
silently falling back to development model loading.

The trusted manifest checksum is maintained separately
in the application source code.

These controls detect unexpected artifact modifications.
They do not constitute cryptographic publisher signing
or independently authenticated build provenance.

## 5. Deployment Architecture

The existing `api` Docker target supports local development.

The dedicated `api-release` target embeds the approved
model release using Docker named build contexts.

This approach preserves the separation between source
code and large model artifacts.

The deployment image provides:

- Non-root execution using UID 10001.
- Root-owned, runtime-user-non-writable model artifacts.
- CPU-only PyTorch dependencies.
- No uv, uvx or pip runtime tooling.
- Hugging Face offline configuration.
- Build-time and startup model integrity verification.
- Included third-party licensing documentation.

## 6. Build Instructions

The approved trained adapter and pinned foundation model
snapshot must be available locally.

Model weights are intentionally excluded from Git.

From the repository root:

```bash
uv run --no-sync python scripts/package_model.py
```

The resulting bundle is stored in:

`artifacts/releases/payvision-v1/`

Verify the release before building:

```bash
uv run --no-sync python -c \
    "from pathlib import Path; from payvision.model_integrity import verify_model_release; verify_model_release(Path('artifacts/releases/payvision-v1'))"
```

Build the deployment image:

```bash
docker build \
    --target api-release \
    --build-context model_bundle=./artifacts/releases/payvision-v1 \
    --build-context release_notices=./docs/model-releases/payvision-v1 \
    --tag payvision-api:release-v1 \
    .
```

Packaging requires the approved model artifacts.
Retraining is not guaranteed to reproduce identical
weight checksums across environments.

## 7. Network-Isolated Deployment Validation

Validation was performed locally using Docker on WSL2.

| Configuration | Value |
|---|---|
| CPU allocation | 3 vCPU |
| Memory limit | 6 GiB |
| Swap allowance | None |
| Network mode | none |
| External mounts | None |
| Runtime UID | 10001 |
| GPU acceleration | Disabled |

All three inference requests returned HTTP 200 and
the expected receipt total of 1591600.

| Measurement | Observed result |
|---|---:|
| Application initialization | 19.53 s |
| First standard inference | 20.921 s |
| Agreement-checked inference | 36.828 s |
| Repeated standard inference | 18.667 s |
| Peak cgroup memory | 2.810 GiB |
| OOM events | 0 |
| Graceful idle shutdown | 2.34 s |
| Container exit code | 0 |

The tested image also exposed functional readiness,
liveness and Prometheus metrics endpoints.

These measurements are single-receipt smoke-test
observations, not representative load-test results
or Azure performance measurements.

## 8. Security Assessment

Assessment date: 2 December 2026.

Scanner: Docker Scout 1.28.0.

The locally validated and scanned image identity was:

`sha256:517fc29befc5ada249ef79d00ec4243feab39973a7e0a6094ece5dbcd8800b2b`

| Severity | Reported findings |
|---|---:|
| Critical | 0 |
| High | 0 |
| Medium | 1 |
| Low | 27 |
| Unspecified | 1 |
| Total | 29 |

The critical/high vulnerability gate returned exit code 0.

The SPDX SBOM contained 239 package entries.
All seven expected application and ML runtime
packages were identified.

SBOM generation took approximately 304.34 seconds.
The subsequent vulnerability lookup took 2.58 seconds.

The SBOM can be reused for vulnerability lookups
against the same unchanged image.

Residual risks are documented in
[security-hardening.md](security-hardening.md).

A passing vulnerability gate does not establish
complete application or model security.

## 9. Model Licensing and Responsible Use

The foundation model is identified upstream as Apache-2.0.
The training dataset is identified upstream as CC-BY-4.0.

Pinned upstream documentation and attribution details
are maintained in
[third-party notices](model-releases/payvision-v1/THIRD_PARTY_NOTICES.md).

PayVision is intended for educational receipt extraction
and AI engineering demonstrations using public or
synthetic data.

Extracted totals are unverified candidates and must
not be used to authorize financial transactions.

Agreement between model predictions does not guarantee
correctness.

## 10. Known Limitations

- Model artifact distribution is not yet automated.
- The validated image was built from a working tree
  containing uncommitted changes.
- Complete signed build provenance is not implemented.
- Broader CPU performance and concurrency testing
  remain outstanding.
- Shutdown during active inference remains untested.
- Azure deployment and resource sizing remain unvalidated.
- Final redistribution and public repository review
  remain outstanding.

PayVision is a production-oriented AI engineering
portfolio project, not a production-certified payment
processing system.
