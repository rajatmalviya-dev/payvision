"""Evaluate the OCR baseline on local training previews."""

import json
from pathlib import Path
from time import perf_counter

from PIL import Image

from payvision.cord import parse_cord_total
from payvision.ocr import (
    extract_receipt_total,
    preprocess_image,
)

PREVIEW_DIR = Path("outputs/cord-preview")
OUTPUT_DIR = Path("outputs/ocr-preview")


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    correct = 0
    abstained = 0
    incorrect = 0
    total_latency = 0.0

    image_paths = sorted(PREVIEW_DIR.glob("receipt_*.png"))

    if not image_paths:
        raise RuntimeError("No receipt preview images found")

    for image_path in image_paths:
        annotation_path = image_path.with_suffix(".json")

        parsed = json.loads(annotation_path.read_text(encoding="utf-8"))

        expected = parse_cord_total(json.dumps({"gt_parse": parsed}))

        with Image.open(image_path) as image:
            preprocess_image(image).save(OUTPUT_DIR / f"{image_path.stem}_processed.png")

            preprocess_image(
                image,
                focus_total=True,
            ).save(OUTPUT_DIR / f"{image_path.stem}_focused.png")

            start = perf_counter()
            prediction = extract_receipt_total(image)
            latency = perf_counter() - start

        total_latency += latency

        print(f"\n--- {image_path.name} ---")
        print("Expected:", expected.total)
        print(
            "Predicted:",
            prediction.total if prediction else None,
        )
        print(f"Latency: {latency:.3f}s")

        if prediction is None:
            abstained += 1
            print("Result: ABSTAINED")

        elif prediction.total == expected.total:
            correct += 1
            print("Result: CORRECT")

        else:
            incorrect += 1
            print("Result: INCORRECT")

    count = len(image_paths)

    print("\n--- OCR preview report ---")
    print("Receipts:", count)
    print("Correct:", correct)
    print("Incorrect:", incorrect)
    print("Abstained:", abstained)
    print(f"Exact match accuracy: {correct / count:.2%}")
    print(f"Extraction coverage: {(count - abstained) / count:.2%}")
    print(f"Mean latency: {total_latency / count:.3f}s")


if __name__ == "__main__":
    main()
