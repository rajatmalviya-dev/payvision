"""Compare OCR, pretrained VLM and LoRA on held-out receipts."""

import json
import math
import subprocess
from argparse import ArgumentParser
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from statistics import mean, median
from time import perf_counter
from typing import Any

import torch
from datasets import IterableDataset, load_dataset
from peft import PeftModel
from PIL import Image
from train_lora import MODEL_REVISION
from transformers import AutoModelForMultimodalLM, AutoProcessor
from vlm_preview import MODEL_ID, PROMPT, parse_prediction

from payvision.cord import (
    DATASET_ID,
    DATASET_REVISION,
    CordAnnotationError,
    normalize_total,
    parse_cord_total,
)
from payvision.ocr import extract_receipt_total
from payvision.schemas import ReceiptTotal

ADAPTER_DIR = Path("artifacts/smolvlm-lora-v1")

SIMPLE_PROMPT = (
    "What is the final grand total on this receipt? "
    "Return only the monetary amount, not the subtotal, "
    "tax, cash tendered or change. "
    "If unreadable, return UNKNOWN."
)

Predictor = Callable[
    [Image.Image],
    tuple[ReceiptTotal | None, str],
]


@dataclass
class Example:
    sample_id: int
    image: Image.Image
    expected: ReceiptTotal


@dataclass
class Result:
    sample_id: int
    expected: str
    predicted: str | None
    status: str
    latency_seconds: float


def load_examples(
    limit: int,
    *,
    split: str,
) -> tuple[list[Example], int]:
    dataset = load_dataset(
        DATASET_ID,
        revision=DATASET_REVISION,
        split=split,
        streaming=True,
    )

    if not isinstance(dataset, IterableDataset):
        raise TypeError("Expected a streaming dataset")

    examples: list[Example] = []
    skipped = 0

    for index, sample in enumerate(dataset.take(limit)):
        try:
            expected = parse_cord_total(sample["ground_truth"])
        except CordAnnotationError:
            skipped += 1
            continue

        examples.append(
            Example(
                sample_id=index,
                image=sample["image"].convert("RGB"),
                expected=expected,
            )
        )

    if not examples:
        raise RuntimeError(f"No eligible {split} receipts")

    return examples, skipped


def predict_ocr(
    image: Image.Image,
) -> tuple[ReceiptTotal | None, str]:
    try:
        prediction = extract_receipt_total(image)
    except subprocess.TimeoutExpired:
        return None, "TIMEOUT"

    if prediction is None:
        return None, "ABSTAINED"

    return prediction, "VALID"


def parse_simple_prediction(
    response: str,
) -> tuple[ReceiptTotal | None, str]:
    value = response.strip()

    if value.upper() == "UNKNOWN":
        return None, "ABSTAINED"

    # Allow a single sentence-ending period.
    value = value.removesuffix(".")

    try:
        amount = normalize_total(value)
    except CordAnnotationError:
        return None, "INVALID_AMOUNT"

    return ReceiptTotal(total=amount), "VALID"


def make_vlm_predictor(
    model: Any,
    processor: Any,
    instruction: str,
    *,
    strict_json: bool,
) -> Predictor:
    messages = [
        {
            "role": "user",
            "content": [
                {"type": "image"},
                {"type": "text", "text": instruction},
            ],
        }
    ]

    prompt = processor.apply_chat_template(
        messages,
        add_generation_prompt=True,
        tokenize=False,
    )

    def predict(
        image: Image.Image,
    ) -> tuple[ReceiptTotal | None, str]:
        inputs = processor(
            text=prompt,
            images=[image],
            return_tensors="pt",
        ).to(
            device="cuda",
            dtype=torch.bfloat16,
        )

        with torch.inference_mode():
            generated = model.generate(
                **inputs,
                max_new_tokens=48,
                do_sample=False,
            )

        input_length = inputs["input_ids"].shape[-1]

        response = processor.batch_decode(
            generated[:, input_length:],
            skip_special_tokens=True,
        )[0].strip()

        if strict_json:
            return parse_prediction(response)

        return parse_simple_prediction(response)

    return predict


def evaluate(
    name: str,
    predictor: Predictor,
    examples: list[Example],
    *,
    gpu: bool,
) -> dict[str, Any]:
    results: list[Result] = []

    if gpu:
        torch.cuda.synchronize()
        torch.cuda.reset_peak_memory_stats()

    print(f"\n--- Evaluating {name} ---")

    for index, example in enumerate(examples, start=1):
        if gpu:
            torch.cuda.synchronize()

        start = perf_counter()

        prediction, status = predictor(example.image)

        if gpu:
            torch.cuda.synchronize()

        latency = perf_counter() - start

        if prediction is not None:
            status = "CORRECT" if prediction.total == example.expected.total else "INCORRECT"

        result = Result(
            sample_id=example.sample_id,
            expected=str(example.expected.total),
            predicted=(str(prediction.total) if prediction is not None else None),
            status=status,
            latency_seconds=latency,
        )

        results.append(result)

        print(
            f"{index:03d}/{len(examples)} | "
            f"Expected: {result.expected} | "
            f"Predicted: {result.predicted} | "
            f"{status} | {latency:.3f}s",
            flush=True,
        )

    count = len(results)

    correct = sum(r.status == "CORRECT" for r in results)
    incorrect = sum(r.status == "INCORRECT" for r in results)
    abstained = sum(r.status == "ABSTAINED" for r in results)

    timeouts = sum(r.status == "TIMEOUT" for r in results)

    invalid = count - correct - incorrect - abstained - timeouts

    covered = correct + incorrect

    latencies = sorted(r.latency_seconds for r in results)

    metrics = {
        "samples": count,
        "correct": correct,
        "incorrect": incorrect,
        "abstained": abstained,
        "invalid": invalid,
        "timeouts": timeouts,
        "timeout_rate": timeouts / count,
        "exact_match_accuracy": correct / count,
        "coverage": covered / count,
        "selective_accuracy": (correct / covered if covered else None),
        "incorrect_rate": incorrect / count,
        "invalid_rate": invalid / count,
        "abstention_rate": abstained / count,
        "mean_latency_seconds": mean(latencies),
        "p50_latency_seconds": median(latencies),
        "p95_latency_seconds": (latencies[math.ceil(0.95 * count) - 1]),
        "peak_vram_gib": (torch.cuda.max_memory_allocated() / 1024**3 if gpu else None),
    }

    return {
        "metrics": metrics,
        "predictions": [asdict(result) for result in results],
    }


def main() -> None:
    parser = ArgumentParser(description="Benchmark receipt extraction models.")

    parser.add_argument(
        "--limit",
        type=int,
        default=30,
        help="Number of validation rows to inspect",
    )

    parser.add_argument(
        "--split",
        choices=["validation", "test"],
        default="validation",
        help="Official dataset split to evaluate",
    )

    args = parser.parse_args()

    if args.limit <= 0:
        parser.error("--limit must be positive")

    if not torch.cuda.is_available():
        raise RuntimeError("CUDA is unavailable")

    manifest = json.loads((ADAPTER_DIR / "training_manifest.json").read_text(encoding="utf-8"))

    expected_config = {
        "model": MODEL_ID,
        "model_revision": MODEL_REVISION,
        "dataset_revision": DATASET_REVISION,
        "prompt": PROMPT,
        "split": "train",
    }

    for key, expected in expected_config.items():
        if manifest.get(key) != expected:
            raise RuntimeError(f"Adapter manifest mismatch: {key}")

    examples, skipped = load_examples(
        args.limit,
        split=args.split,
    )

    print("Split:", args.split)
    print("Eligible receipts:", len(examples))
    print("Excluded annotations:", skipped)

    results = {}

    results["ocr"] = evaluate(
        "Tesseract OCR",
        predict_ocr,
        examples,
        gpu=False,
    )

    processor = AutoProcessor.from_pretrained(
        MODEL_ID,
        revision=MODEL_REVISION,
        trust_remote_code=False,
        size={"longest_edge": 1536},
    )

    base_model = AutoModelForMultimodalLM.from_pretrained(
        MODEL_ID,
        revision=MODEL_REVISION,
        dtype=torch.bfloat16,
        attn_implementation="sdpa",
        use_safetensors=True,
        trust_remote_code=False,
    ).to("cuda")

    base_model.eval()

    results["pretrained_strict"] = evaluate(
        "Pretrained VLM - strict JSON",
        make_vlm_predictor(
            base_model,
            processor,
            PROMPT,
            strict_json=True,
        ),
        examples,
        gpu=True,
    )

    results["pretrained_simple"] = evaluate(
        "Pretrained VLM - simple prompt",
        make_vlm_predictor(
            base_model,
            processor,
            SIMPLE_PROMPT,
            strict_json=False,
        ),
        examples,
        gpu=True,
    )

    adapted_model = PeftModel.from_pretrained(
        base_model,
        str(ADAPTER_DIR),
        is_trainable=False,
    )

    adapted_model.eval()

    results["lora_v1"] = evaluate(
        "LoRA fine-tuned VLM",
        make_vlm_predictor(
            adapted_model,
            processor,
            PROMPT,
            strict_json=True,
        ),
        examples,
        gpu=True,
    )

    report = {
        "model": MODEL_ID,
        "model_revision": MODEL_REVISION,
        "dataset": DATASET_ID,
        "dataset_revision": DATASET_REVISION,
        "split": args.split,
        "requested_rows": args.limit,
        "eligible_receipts": len(examples),
        "excluded_annotations": skipped,
        "adapter": str(ADAPTER_DIR),
        "strict_prompt": PROMPT,
        "simple_prompt": SIMPLE_PROMPT,
        "max_new_tokens": 48,
        "processor_longest_edge": 1536,
        "precision": "bfloat16",
        "torch_version": torch.__version__,
        "gpu": torch.cuda.get_device_name(0),
        "results": results,
    }

    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")

    output_path = Path(f"outputs/evaluation-{args.split}-{timestamp}.json")

    output_path.parent.mkdir(parents=True, exist_ok=True)

    output_path.write_text(
        json.dumps(report, indent=2),
        encoding="utf-8",
    )

    print("\n--- FINAL BENCHMARK ---")

    for name, result in results.items():
        metrics = result["metrics"]

        print(f"\n{name}")
        print(f"  Correct: {metrics['correct']}")
        print(f"  Incorrect: {metrics['incorrect']}")
        print(f"  Abstained: {metrics['abstained']}")
        print(f"  Invalid: {metrics['invalid']}")
        print(f"  Timeouts: {metrics['timeouts']}")
        print(f"  Accuracy: {metrics['exact_match_accuracy']:.2%}")
        print(f"  Coverage: {metrics['coverage']:.2%}")
        print(f"  Mean latency: {metrics['mean_latency_seconds']:.3f}s")
        print(f"  P95 latency: {metrics['p95_latency_seconds']:.3f}s")
        print(f"  Peak VRAM: {metrics['peak_vram_gib']}")

    print("\nReport saved:", output_path)


if __name__ == "__main__":
    main()
