# PayVision

A production-oriented multimodal AI system for structured
payment evidence extraction from receipt images.

PayVision demonstrates the end-to-end AI engineering lifecycle:
dataset preparation, OCR benchmarking, foundation model evaluation,
parameter-efficient fine-tuning, experiment tracking, model serving,
observability, automated testing and containerization.

## Project overview

Financial document processing requires more than extracting text.
AI systems must identify relevant monetary values, produce structured
outputs, handle uncertain predictions and operate within controlled
engineering environments.

PayVision extracts the final grand total from receipt images using
a fine-tuned vision-language model and a deterministic decision policy.

The system is designed as a financial technology portfolio project,
not as a production payment-processing service.

## Key features

- Traditional OCR baseline using Tesseract.
- Multimodal inference using SmolVLM-500M-Instruct.
- Parameter-efficient fine-tuning using LoRA.
- Reproducible dataset and model revision pinning.
- Structured output validation using Pydantic.
- Standard and agreement-checked inference modes.
- Explicit review-required decisions for unsupported predictions.
- Experiment tracking and evaluation using MLflow.
- FastAPI inference service.
- Interactive Streamlit demonstration interface.
- Structured application logging and Prometheus metrics.
- Automated testing and GitHub Actions CI.
- Separate, non-root API and frontend Docker containers.

## Model evaluation

### Dataset

The project uses the CORD-v2 receipt understanding dataset.

Dataset: https://huggingface.co/datasets/naver-clova-ix/cord-v2

The official training, validation and test splits are preserved.

Only receipts with supported and valid grand-total annotations
are included in the extraction evaluation.

### Foundation model

Model: HuggingFaceTB/SmolVLM-500M-Instruct

https://huggingface.co/HuggingFaceTB/SmolVLM-500M-Instruct

The pretrained model is adapted to structured receipt-total
extraction using Low-Rank Adaptation (LoRA).

### Fine-tuning configuration

| Parameter | Value |
|---|---|
| Training examples | 256 |
| LoRA rank | 8 |
| LoRA alpha | 16 |
| LoRA dropout | 0.05 |
| Learning rate | 2e-4 |
| Gradient accumulation | 4 |
| Optimizer updates | 64 |
| Trainable parameters | 819,200 |
| Trainable parameter ratio | 0.1612% |
| Training duration | Approximately 6.5 minutes |
| Peak training GPU memory | 1.792 GiB |
| Training hardware | NVIDIA RTX 3050, 6 GB |

### Held-out test results

Evaluation was performed on 95 eligible receipts from the
100-receipt official test split.

Five receipts were excluded because their annotations did not
meet the supported parsing criteria.

| Method | Exact-match accuracy |
|---|---:|
| Traditional OCR | 15.79% |
| Pretrained VLM — strict JSON prompt | 0.00% |
| Pretrained VLM — simple prompt | 72.63% |
| LoRA fine-tuned VLM — strict JSON prompt | 87.37% |

Fine-tuning improved exact-match accuracy by 14.74 percentage
points compared with the simple-prompt pretrained baseline.

Incorrect predictions decreased from 26 to 12, representing
a 53.85% reduction in incorrect predictions.

The strict pretrained prompt failed to produce outputs accepted
by the structured-output parser. This does not establish that
the pretrained model lacks receipt-reading capability.

### Agreement-checked inference

The agreement policy compares the fine-tuned model prediction
with a pretrained-model prediction.

| Metric | Held-out test result |
|---|---:|
| Coverage | 78.95% |
| Accuracy among accepted predictions | 89.33% |
| Correct accepted predictions | 67 |
| Incorrect accepted predictions | 8 |
| Receipts requiring review | 20 |

The agreement policy was selected using validation results
before evaluation on the held-out test split.

Model agreement is not a calibrated confidence score.
Both predictions originate from the same foundation model
and may share correlated errors.

All extracted values remain unverified candidates and must
not be used to authorize financial transactions.

## System architecture

```mermaid
flowchart TD
    A[User / Browser] --> B[Streamlit Frontend]
    B --> C[FastAPI Inference API]
    C --> D[Image Validation]
    D --> E[Inference Engine]
    E --> F[SmolVLM Base Model]
    E --> G[LoRA Adapter]
    E --> H[Deterministic Decision Policy]
    H --> I[Structured Extraction Result]
    I --> C
    C --> J[Structured Logs]
    C --> K[Prometheus Metrics]
    C --> B
```

The frontend and inference API run in separate containers.

The frontend communicates with the API through an internal
Docker network and does not require heavyweight machine
learning dependencies.

The API loads the model during application startup and
reuses the inference engine across requests.

## Technology stack

| Layer | Technology |
|---|---|
| Programming language | Python 3.12 |
| Dependency management | uv |
| Data validation | Pydantic |
| Dataset management | Hugging Face Datasets |
| Traditional OCR | Tesseract |
| Deep learning | PyTorch |
| Foundation model | SmolVLM-500M-Instruct |
| Model framework | Hugging Face Transformers |
| Fine-tuning | PEFT / LoRA |
| Experiment tracking | MLflow |
| API serving | FastAPI / Uvicorn |
| Frontend | Streamlit |
| HTTP client | HTTPX |
| Observability | Structured logging / Prometheus |
| Testing | pytest / pytest-cov |
| Static analysis | Ruff / Pyright |
| Git hooks | pre-commit |
| Continuous integration | GitHub Actions |
| Containerization | Docker / Docker Compose |
| Cloud deployment | Azure Container Apps (planned) |

## Repository structure

```text
payvision/
├── .github/
│   └── workflows/
├── config/
│   └── logging.json
├── frontend/
│   └── app.py
├── scripts/
├── src/
│   └── payvision/
├── tests/
├── artifacts/          # Generated locally; excluded from Git
├── outputs/            # Generated locally; excluded from Git
├── .dockerignore
├── .gitignore
├── .pre-commit-config.yaml
├── .python-version
├── compose.yaml
├── Dockerfile
├── pyproject.toml
├── uv.lock
└── README.md
```

## Local development

### Prerequisites

- Python 3.12.16
- uv
- Git
- Docker with Docker Compose
- Tesseract for OCR baseline experiments
- NVIDIA GPU and compatible drivers for CUDA-based training

### Clone the repository

```bash
git clone https://github.com/rajatmalviya-dev/payvision.git
cd payvision
```

### CPU development environment

```bash
uv sync --locked --extra cpu --group tracking --group demo
```

### GPU development environment

```bash
uv sync --locked --extra gpu --group tracking --group demo
```

The CPU and GPU dependency profiles are mutually exclusive.

After synchronizing the selected environment, use
`uv run --no-sync` to preserve the installed dependency profile.

## Quality checks

```bash
uv lock --check

uv run --no-sync ruff check .

uv run --no-sync ruff format --check .

uv run --no-sync pyright

uv run --no-sync pytest \
    -m "not gpu and not integration" \
    --cov=payvision \
    --cov-branch \
    --cov-report=term-missing

uv run --no-sync pip-audit
```

Install the Git hooks:

```bash
uv run --no-sync pre-commit install
```

Python CI validates formatting, linting, static types,
unit tests and dependency vulnerability checks.

The latest local regression run passed 136 unit tests.

GPU integration testing is performed separately from
CPU-only continuous integration.

## Model artifacts

The trained adapter is generated locally and is not committed
to the Git repository.

Expected adapter location:

```text
artifacts/smolvlm-lora-v1/
```

The API verifies the expected model configuration and adapter
weights during initialization.

Adapter SHA-256:

```text
dc0492f993eb0b96e5a4ce753a61ee54d73b8282aa795cc36c40d4daaba09a36
```

A fresh clone requires the matching trained adapter before
model-serving startup can succeed.

A reproducible artifact distribution mechanism is planned
as part of cloud deployment.

### Model artifact permissions

The API container runs as a non-root user with UID 10001.
The trained LoRA adapter is mounted read-only.

For the non-sensitive demonstration adapter, ensure that
the model weights are readable by the container:

```bash
chmod 644 artifacts/smolvlm-lora-v1/adapter_model.safetensors
```

Verify the adapter checksum:

```bash
sha256sum artifacts/smolvlm-lora-v1/adapter_model.safetensors
```

A missing, unreadable or modified adapter prevents successful
application initialization.

Do not run the container as root to bypass file permission
errors.

For sensitive production artifacts, use restricted access
controls and a managed artifact delivery mechanism.

## Run with Docker

The matching trained adapter must be available before
starting the containers.

Build the images:

```bash
docker compose build api
docker compose build frontend
```

Start the application:

```bash
docker compose up -d --wait --wait-timeout 600
```

Check container health:

```bash
docker compose ps
```

The initial startup downloads the pinned foundation model
into a persistent Hugging Face cache volume.

### Application endpoints

| Service | URL |
|---|---|
| Streamlit frontend | http://localhost:8501 |
| API documentation | http://localhost:8000/docs |
| Liveness endpoint | http://localhost:8000/health/live |
| Readiness endpoint | http://localhost:8000/health/ready |
| Prometheus metrics | http://localhost:8000/metrics |

### Example inference request

The following example assumes a receipt image is available
at the specified path.

```bash
curl -X POST \
  "http://localhost:8000/v1/receipts/extract?mode=standard" \
  -H "Content-Type: image/png" \
  --data-binary @outputs/cord-preview/receipt_000.png
```

Example response:

```json
{
  "mode": "standard",
  "status": "candidate",
  "total": "1591600",
  "reason": "single_model_prediction"
}
```

For agreement-checked inference, use:

```text
/v1/receipts/extract?mode=agreement_checked
```

### Stop the application

```bash
docker compose down
```

The named model-cache volume is retained unless explicitly
removed.

## Performance and resource profiling

Local container testing was performed using Docker Desktop
with WSL2 on a Lenovo LOQ laptop.

Hardware:

- AMD Ryzen 5 7235HS
- 24 GB system RAM
- NVIDIA RTX 3050 with 6 GB VRAM

### Inference smoke-test latency

| Environment | Standard | Agreement checked |
|---|---:|---:|
| Native GPU | 2.00 s | 3.63 s |
| Native CPU | 12.69 s | 35.08 s |
| Docker CPU — 2 threads | 17.50 s | 31.68 s |

These measurements are individual smoke tests, not
statistically representative performance benchmarks.

### Container resource consumption

| Metric | API | Frontend |
|---|---:|---:|
| Image size | 1.95 GB | 903 MB |
| Docker stats memory | 2.55 GiB | 84.25 MiB |
| Peak cgroup memory | 3.731 GiB | 0.099 GiB |

The cgroup peak includes startup allocations and may
include filesystem cache.

Both containers passed health checks and end-to-end
functional validation.

## Security and responsible AI

Implemented controls include:

- Non-root container execution.
- Read-only adapter mounting.
- SHA-256 adapter integrity verification.
- Pinned dataset and foundation model revisions.
- Safe model-weight serialization.
- Remote model code execution disabled.
- Dropped Linux container capabilities.
- No-new-privileges container configuration.
- Bounded image uploads and image validation.
- Controlled inference concurrency.
- Structured output validation.
- Explicit review-required decisions.
- Localhost-only published Docker ports.
- Structured request logging without receipt contents.

These controls reduce risk but do not establish production
security, regulatory compliance or PCI DSS compliance.

Container vulnerability scanning, SBOM generation,
cloud authentication and managed artifact delivery remain
outstanding.

Only public or synthetic demonstration receipts should
be submitted to the application.


### Container Security and Supply Chain

PayVision uses a hardened multi-stage container architecture
based on Debian 13.8 slim, with separate build and runtime
environments.

Security controls include:

- Digest-pinned container base images.
- Locked Python dependencies.
- Non-root container execution.
- Removal of unnecessary runtime package management tools.
- Separate inference and frontend dependency environments.
- SPDX 2.3 software bills of materials.
- Automated vulnerability security gates.
- Model adapter integrity verification.

#### Measured Security Improvements

| Metric | Before | After |
|---|---:|---:|
| Distinct vulnerability IDs per image | 99 | 29 |
| High-severity findings per image | 11 | 0 |
| Critical findings per image | 0 | 0 |
| API image disk usage | 1.95 GB | 1.87 GB |
| Frontend image disk usage | 903 MB | 831 MB |

The observed reduction in distinct vulnerability IDs was
approximately 70.7%. Baseline and hardened assessments used
different scan input methods.

Existing SBOMs enabled vulnerability lookups in approximately
two seconds per image.

#### Security Evidence Collection

Generate local SBOMs, vulnerability reports and image metadata:

```bash
./scripts/scan_images.sh
```

Reports are stored under `outputs/security/`.

Docker Scout authentication is required.

The local critical/high security gates have passed for both
hardened images. Residual vulnerabilities remain subject to
risk assessment.

See the [Container Security and Supply Chain documentation](docs/security-hardening.md)
for the complete assessment, release policy, performance
measurements and known limitations.

## Observability

The inference API provides:

- Liveness and readiness endpoints.
- Request identifiers.
- Structured application logs.
- HTTP request counters.
- HTTP request latency histograms.
- Error status reporting.

Training and evaluation experiments are tracked using
MLflow, including model configuration, extraction metrics,
latency and resource measurements.


## Verified Model Deployment

PayVision supports a self-contained CPU deployment
image containing a pinned foundation model and
fine-tuned LoRA adapter.

The deployment implementation includes:

- Versioned model release manifests.
- SHA-256 verification of all 15 model artifacts.
- Fail-closed model integrity validation.
- Offline model loading and inference.
- Non-root container execution.
- Runtime-user-non-writable model artifacts.
- SPDX SBOM and vulnerability security gates.

### Deployment Validation Results

| Measurement | Observed result |
|---|---:|
| Network-isolated inference | 3/3 successful |
| Mean standard CPU inference | 19.79 s |
| Agreement-checked CPU inference | 36.83 s |
| Peak container memory | 2.81 GiB |
| Container memory limit | 6 GiB |
| OOM events | 0 |
| Graceful shutdown | Passed |
| Critical/high vulnerability gate | Passed |

These results were obtained from local smoke tests
using a single public receipt under Docker resource
constraints. They are not production load-test results.

For implementation details, model provenance,
deployment instructions and security evidence, see:

- [Model Release Engineering](docs/model-release.md)
- [Container Security](docs/security-hardening.md)
- [Approved Release Manifest](docs/model-releases/payvision-v1/release-manifest.json)
- [Third-Party Notices](docs/model-releases/payvision-v1/THIRD_PARTY_NOTICES.md)

## Cloud deployment roadmap

The planned deployment platform is Microsoft Azure.

The proposed architecture includes:

- Azure Container Apps for CPU inference and frontend hosting.
- Azure Container Registry for container images.
- Versioned model artifacts embedded in the inference image.
- Immutable container image references for deployment.
- Internal inference API ingress.
- Authenticated external frontend access.
- Managed identities and workload identity federation.
- Azure Monitor for operational observability.
- Scale-to-zero configuration where appropriate.
- Cost monitoring and budget alerts.

Cloud resource sizing will be validated against measured
memory consumption and inference latency.

Deployment is subject to Azure free-tier eligibility,
supported resource configurations and cost verification.

No Azure deployment has been completed yet.


## Azure infrastructure

PayVision includes a locally validated Azure deployment architecture
implemented using modular Bicep templates.

### Infrastructure capabilities

- Azure Container Apps Consumption workload profile.
- Standard Azure Container Registry.
- Passwordless image pulls using managed identity.
- Registry-scoped least-privilege RBAC.
- Internal inference API ingress.
- Microsoft Entra frontend authentication.
- Explicit user authorization policy.
- Immutable container image digest references.
- Self-contained offline model releases.
- Startup, readiness and liveness probes.
- Scale-to-zero with bounded replica counts.
- Fail-closed subscription financial preflight.

### Infrastructure validation

Run the infrastructure quality checks locally:

```bash
uv run --no-sync ruff check infra
uv run --no-sync ruff format --check infra
uv run --no-sync pyright infra

uv run --no-sync pytest infra/tests \
    -o addopts="" \
    --strict-markers \
    --strict-config \
    -v
```

Azure CLI and Bicep CLI 0.49.2 are required for the
infrastructure compilation tests.

The infrastructure test suite contains 24 tests covering
deployment configuration, security regression scenarios
and subscription preflight policy.

The dedicated Infrastructure CI workflow runs without Azure
credentials, GPU hardware or model weights.

### Deployment status

The Azure infrastructure has been compiled and statically
validated locally.

Cloud deployment remains pending subscription financial
approval and runtime validation.

No production availability SLA, PCI DSS certification or
zero-cost billing guarantee is claimed.

### Operational documentation

- [Azure deployment runbook](docs/azure-deployment-runbook.md)
- [Azure architecture decision record](docs/adr/azure-container-apps-deployment.md)
- [Model release documentation](docs/model-release.md)
- [Container security hardening](docs/security-hardening.md)


## Project status

### AI and machine learning

- [x] Engineering foundation
- [x] Dataset inspection and validation
- [x] Traditional OCR baseline
- [x] Pretrained multimodal model evaluation
- [x] LoRA fine-tuning
- [x] Held-out test evaluation
- [x] Experiment tracking
- [x] Deterministic inference policy
- [x] Reusable inference engine

### Application engineering

- [x] FastAPI inference service
- [x] Application observability
- [x] Streamlit demonstration interface
- [x] Automated Python CI
- [x] Docker containerization
- [x] Containerized inference smoke tests
- [x] Initial resource profiling

### Security and MLOps

- [x] Automated container CI
- [x] Hardened non-root container runtimes
- [x] Container vulnerability scanning
- [x] Software Bill of Materials (SBOM)
- [x] Automated critical/high vulnerability gates
- [x] Versioned model release packaging
- [x] Model artifact integrity verification
- [x] Model tamper-detection tests
- [x] Self-contained model deployment image
- [x] Network-isolated inference validation
- [x] Resource-constrained container validation
- [x] Local release image security assessment
- [ ] Automated model release distribution
- [ ] Automated release-image build and deployment pipeline
- [ ] Comprehensive workload and concurrency testing

### Cloud deployment and publication

- [ ] Azure infrastructure provisioning
- [ ] Azure Container Registry integration
- [ ] Azure Container Apps deployment
- [ ] Cloud authentication and access controls
- [ ] Cloud monitoring and cost validation
- [ ] Cloud deployment automation
- [ ] Final repository publication review

## Limitations

- Evaluation is limited to the CORD-v2 receipt dataset.
- The fine-tuning dataset is relatively small.
- Generalization to unseen receipt formats, languages and
  currencies has not been established.
- Agreement between models does not guarantee correctness.
- CPU inference has substantially higher latency than
  GPU inference.
- Full production load testing has not been performed.
- The local inference API does not implement authentication.
- Sensitive financial data handling has not been validated.
- The system is not intended to authorize payments or make
  autonomous financial decisions.

## Disclaimer

PayVision is an educational AI engineering portfolio project.

It is not a certified financial product, payment-processing
service or regulatory-compliant document-processing system.

All extracted financial values require independent
verification before use.
