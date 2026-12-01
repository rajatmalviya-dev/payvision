"""Smoke-test the reusable receipt inference engine."""

from argparse import ArgumentParser
from pathlib import Path
from time import perf_counter

from PIL import Image

from payvision.inference_policy import InferenceMode
from payvision.vlm import ReceiptInferenceEngine


def main() -> None:
    parser = ArgumentParser(description="Smoke-test PayVision inference.")

    parser.add_argument(
        "--device",
        choices=["auto", "cpu", "cuda"],
        default="auto",
    )

    parser.add_argument(
        "--image",
        type=Path,
        default=Path("outputs/cord-preview/receipt_000.png"),
    )

    parser.add_argument(
        "--adapter-dir",
        type=Path,
        default=Path("artifacts/smolvlm-lora-v1"),
    )

    args = parser.parse_args()

    start = perf_counter()

    engine = ReceiptInferenceEngine(
        args.adapter_dir,
        device=args.device,
    )

    print("Device:", engine.device)
    print("Precision:", engine.precision)
    print(f"Model load time: {perf_counter() - start:.3f}s")

    modes: tuple[InferenceMode, ...] = (
        "standard",
        "agreement_checked",
        "standard",
    )

    with Image.open(args.image) as image:
        for mode in modes:
            start = perf_counter()

            decision = engine.extract(
                image,
                mode=mode,
            )

            print(f"\n--- {mode} ---")
            print(decision.model_dump_json(indent=2))
            print(f"Latency: {perf_counter() - start:.3f}s")

    print("\nInference smoke test: COMPLETED")


if __name__ == "__main__":
    main()
