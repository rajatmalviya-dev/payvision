# PayVision

A multimodal AI system for structured payment evidence extraction from receipt images.

## Project objectives

- Extract structured financial information from receipt images.
- Compare traditional OCR with vision-language models.
- Fine-tune a foundation model using parameter-efficient techniques.
- Evaluate extraction accuracy, latency and resource consumption.
- Implement deterministic validation and automated quality checks.
- Deploy a containerized inference API on AWS.

## Technology stack

**Implemented:** Python 3.12, uv, Pydantic, Ruff, Pyright, pytest and pre-commit.

**Planned:** PyTorch, Hugging Face Transformers, PEFT, MLflow, FastAPI, Docker and AWS.

## Local development

```bash
uv sync --locked
```

## Quality checks

```bash
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked pyright
uv run --locked pytest --cov=payvision
uv run --locked pip-audit
```

## Project status

Under active development. Currently implementing the engineering foundation and financial data validation layer.

This project is an educational prototype and is not intended to process live payment data.