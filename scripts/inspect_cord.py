import json
from pathlib import Path

from datasets import IterableDataset, load_dataset
from huggingface_hub import HfApi

DATASET_ID = "naver-clova-ix/cord-v2"
OUTPUT_DIR = Path("outputs/cord-preview")
SAMPLE_COUNT = 3


def main() -> None:
    """Inspect a small sample of the CORD training dataset."""

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # Resolve the dataset's current immutable revision.
    revision = HfApi().dataset_info(DATASET_ID).sha

    if revision is None:
        raise RuntimeError("Could not resolve dataset revision")

    print("Dataset:", DATASET_ID)
    print("Revision:", revision)

    dataset = load_dataset(
        DATASET_ID,
        revision=revision,
        split="train",
        streaming=True,
    )

    if not isinstance(dataset, IterableDataset):
        raise TypeError("Expected a streaming dataset")

    print("Features:", dataset.features)

    for index, sample in enumerate(dataset.take(SAMPLE_COUNT)):
        image = sample["image"]
        annotation = json.loads(sample["ground_truth"])
        parsed = annotation["gt_parse"]

        image_path = OUTPUT_DIR / f"receipt_{index:03d}.png"

        image.convert("RGB").save(image_path)

        annotation_path = OUTPUT_DIR / f"receipt_{index:03d}.json"

        annotation_path.write_text(
            json.dumps(parsed, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

        print(f"\n--- Receipt {index + 1} ---")
        print("Image dimensions:", image.size)
        print("Image mode:", image.mode)
        print("Annotation keys:", list(annotation))
        print("Parsed fields:", list(parsed))
        print("Menu type:", type(parsed.get("menu")).__name__)
        print("Total annotation:", parsed.get("total"))
        print("Saved image:", image_path)
        print("Saved annotation:", annotation_path)

    manifest = {
        "dataset": DATASET_ID,
        "revision": revision,
        "split": "train",
        "requested_samples": SAMPLE_COUNT,
    }

    (OUTPUT_DIR / "manifest.json").write_text(
        json.dumps(manifest, indent=2),
        encoding="utf-8",
    )

    print("\nDataset inspection: COMPLETED")


if __name__ == "__main__":
    main()
