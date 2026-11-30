"""Profile receipt total annotations before model training."""

from collections import Counter

from datasets import IterableDataset, load_dataset

from payvision.cord import (
    DATASET_ID,
    DATASET_REVISION,
    CordAnnotationError,
    parse_cord_total,
)

SAMPLE_COUNT = 800


def main() -> None:
    dataset = load_dataset(
        DATASET_ID,
        revision=DATASET_REVISION,
        split="train",
        streaming=True,
    )

    if not isinstance(dataset, IterableDataset):
        raise TypeError("Expected a streaming dataset")

    # Images are not needed for annotation profiling.
    dataset = dataset.select_columns(["ground_truth"])

    accepted = 0
    rejected = 0
    rejection_reasons: Counter[str] = Counter()

    print("Dataset:", DATASET_ID)
    print("Revision:", DATASET_REVISION)
    print("Split: train")

    for index, sample in enumerate(dataset.take(SAMPLE_COUNT)):
        try:
            result = parse_cord_total(sample["ground_truth"])
            accepted += 1

            if index < 5:
                print(
                    f"Sample {index}:",
                    result.model_dump_json(),
                )

        except CordAnnotationError as exc:
            rejected += 1
            rejection_reasons[str(exc)] += 1

    total = accepted + rejected

    if total == 0:
        raise RuntimeError("No dataset samples received")

    print("\n--- Data quality report ---")
    print("Samples inspected:", total)
    print("Accepted:", accepted)
    print("Rejected:", rejected)
    print(f"Acceptance rate: {accepted / total:.2%}")

    print("\n--- Rejection reasons ---")

    for reason, count in rejection_reasons.most_common():
        print(f"{count}: {reason}")

    print("\nDataset profiling: COMPLETED")


if __name__ == "__main__":
    main()
