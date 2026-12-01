"""Integration tests using the real trained model."""

from decimal import Decimal
from pathlib import Path

import pytest
import torch
from PIL import Image

from payvision.vlm import ReceiptInferenceEngine

ADAPTER_DIR = Path("artifacts/smolvlm-lora-v1")

IMAGE_PATH = Path("outputs/cord-preview/receipt_000.png")


@pytest.mark.integration
@pytest.mark.gpu
def test_gpu_inference_and_adapter_restoration() -> None:
    if not torch.cuda.is_available():
        pytest.skip("CUDA is unavailable")

    if not ADAPTER_DIR.is_dir():
        pytest.skip("Trained adapter is unavailable")

    if not IMAGE_PATH.is_file():
        pytest.skip("Receipt fixture is unavailable")

    engine = ReceiptInferenceEngine(
        ADAPTER_DIR,
        device="cuda",
    )

    with Image.open(IMAGE_PATH) as image:
        first = engine.extract(
            image,
            mode="standard",
        )

        agreement = engine.extract(
            image,
            mode="agreement_checked",
        )

        last = engine.extract(
            image,
            mode="standard",
        )

    assert engine.device == "cuda"

    assert first.status == "candidate"
    assert first.total == Decimal("1591600")

    assert agreement.status == "candidate"
    assert agreement.total == first.total

    assert first == last
