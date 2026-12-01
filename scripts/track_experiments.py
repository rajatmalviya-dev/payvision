"""Import PayVision training and evaluation runs into MLflow."""

import json
from argparse import ArgumentParser
from decimal import Decimal
from pathlib import Path
from statistics import mean

import mlflow

EXPERIMENT_NAME = "payvision-receipt-extraction"

TRACKING_URI = "sqlite:///mlflow.db"

TRAINING_DIRS = [
    Path("artifacts/smolvlm-lora-smoke"),
    Path("artifacts/smolvlm-lora-v1"),
]


def configure_tracking() -> None:
    mlflow.set_tracking_uri(TRACKING_URI)

    experiment = mlflow.get_experiment_by_name(EXPERIMENT_NAME)

    if experiment is None:
        mlflow.create_experiment(
            EXPERIMENT_NAME,
            artifact_location=Path("mlruns").resolve().as_uri(),
        )

    mlflow.set_experiment(EXPERIMENT_NAME)


def log_training(adapter_dir: Path) -> None:
    manifest_path = adapter_dir / "training_manifest.json"

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    with mlflow.start_run(
        run_name=f"train-{adapter_dir.name}",
        tags={
            "stage": "training",
            "method": "lora",
            "imported": "true",
        },
    ):
        parameter_names = [
            "model",
            "model_revision",
            "dataset",
            "dataset_revision",
            "split",
            "seed",
            "samples",
            "gradient_accumulation",
            "learning_rate",
            "lora_rank",
            "lora_alpha",
            "lora_dropout",
            "precision",
            "shuffle",
        ]

        mlflow.log_params({key: manifest[key] for key in parameter_names if key in manifest})

        mlflow.log_metrics(
            {
                "mean_training_loss": mean(manifest["losses"]),
                "optimizer_steps": manifest["optimizer_steps"],
                "training_seconds": manifest["elapsed_seconds"],
                "peak_vram_gib": manifest["peak_vram_gib"],
                "skipped_annotations": manifest["skipped"],
            }
        )

        for step, loss in enumerate(manifest["losses"], start=1):
            mlflow.log_metric(
                "training_sample_loss",
                loss,
                step=step,
            )

        mlflow.log_artifacts(
            str(adapter_dir),
            artifact_path="adapter",
        )

    print(f"Imported training: {adapter_dir.name}")


def log_evaluation(report: dict) -> None:
    for name, result in report["results"].items():
        with mlflow.start_run(
            run_name=f"{report['split']}-{name}",
            tags={
                "stage": "evaluation",
                "method": name,
                "imported": "true",
            },
        ):
            mlflow.log_params(
                {
                    "model": report["model"],
                    "model_revision": report["model_revision"],
                    "dataset": report["dataset"],
                    "dataset_revision": report["dataset_revision"],
                    "split": report["split"],
                    "eligible_receipts": report["eligible_receipts"],
                    "excluded_annotations": report["excluded_annotations"],
                    "gpu": report["gpu"],
                    "torch_version": report["torch_version"],
                }
            )

            metrics: dict[str, float] = {
                str(key): float(value)
                for key, value in result["metrics"].items()
                if isinstance(value, (int, float))
            }

            mlflow.log_metrics(metrics)

            mlflow.log_dict(
                result,
                "evaluation.json",
            )

        print(f"Imported evaluation: {name}")


def evaluate_agreement(report: dict) -> dict:
    simple = {
        row["sample_id"]: row for row in report["results"]["pretrained_simple"]["predictions"]
    }

    lora = {row["sample_id"]: row for row in report["results"]["lora_v1"]["predictions"]}

    if simple.keys() != lora.keys():
        raise ValueError("Evaluation sample IDs do not match")

    correct = 0
    incorrect = 0
    review = 0
    decisions = []

    for sample_id, first in simple.items():
        second = lora[sample_id]

        expected = Decimal(first["expected"])

        if expected != Decimal(second["expected"]):
            raise ValueError(f"Ground truth mismatch: {sample_id}")

        first_amount = first["predicted"]
        second_amount = second["predicted"]

        if (
            first_amount is None
            or second_amount is None
            or Decimal(first_amount) != Decimal(second_amount)
        ):
            review += 1
            status = "REVIEW_REQUIRED"

        elif Decimal(first_amount) == expected:
            correct += 1
            status = "CORRECT"

        else:
            incorrect += 1
            status = "INCORRECT"

        decisions.append(
            {
                "sample_id": sample_id,
                "expected": str(expected),
                "pretrained": first_amount,
                "lora": second_amount,
                "status": status,
            }
        )

    count = len(simple)
    accepted = correct + incorrect

    metrics = {
        "samples": count,
        "correct": correct,
        "incorrect": incorrect,
        "review_required": review,
        "coverage": accepted / count,
        "exact_match_accuracy": correct / count,
        "incorrect_rate": incorrect / count,
        "review_rate": review / count,
        "selective_accuracy": (correct / accepted if accepted else None),
    }

    return {
        "metrics": metrics,
        "decisions": decisions,
    }


def log_agreement(report: dict) -> None:
    result = evaluate_agreement(report)

    with mlflow.start_run(
        run_name=f"{report['split']}-agreement",
        tags={
            "stage": "evaluation",
            "method": "agreement",
            "evaluation_type": "retrospective",
        },
    ):
        mlflow.log_params(
            {
                "policy": "exact_decimal_agreement",
                "split": report["split"],
                "dataset_revision": report["dataset_revision"],
                "model_revision": report["model_revision"],
            }
        )

        mlflow.log_metrics(
            {key: value for key, value in result["metrics"].items() if value is not None}
        )

        mlflow.log_dict(
            result,
            "agreement_evaluation.json",
        )

    print("\n--- AGREEMENT BENCHMARK ---")
    print(
        json.dumps(
            result["metrics"],
            indent=2,
        )
    )


def main() -> None:
    parser = ArgumentParser(description="Import PayVision MLflow experiments.")

    parser.add_argument(
        "--report",
        type=Path,
        required=True,
        help="Path to an evaluation JSON report",
    )

    parser.add_argument(
        "--skip-training",
        action="store_true",
        help="Import evaluation runs without importing training again",
    )

    args = parser.parse_args()

    report = json.loads(args.report.read_text(encoding="utf-8"))

    configure_tracking()

    if not args.skip_training:
        for adapter_dir in TRAINING_DIRS:
            log_training(adapter_dir)

    log_evaluation(report)
    log_agreement(report)

    print("\nExperiment:", EXPERIMENT_NAME)
    print("Tracking URI:", TRACKING_URI)
    print("MLflow import: COMPLETED")


if __name__ == "__main__":
    main()
