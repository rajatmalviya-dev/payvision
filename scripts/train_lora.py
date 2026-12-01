"""Run a supervised LoRA training smoke test on CORD-v2."""

import json
from argparse import ArgumentParser
from pathlib import Path
from time import perf_counter

import torch
from datasets import IterableDataset, load_dataset
from peft import LoraConfig, get_peft_model
from torch import nn
from transformers import AutoModelForMultimodalLM, AutoProcessor
from vlm_preview import MODEL_ID, PROMPT

from payvision.cord import (
    DATASET_ID,
    DATASET_REVISION,
    CordAnnotationError,
    parse_cord_total,
)

MODEL_REVISION = "753c1752602b5e739af7a7fa6947a635051897a3"

GRAD_ACCUM = 4
LEARNING_RATE = 2e-4
SEED = 42


def parse_args():
    parser = ArgumentParser(description="Fine-tune SmolVLM using LoRA on CORD-v2.")

    parser.add_argument(
        "--samples",
        type=int,
        default=16,
        help="Number of valid training receipts",
    )

    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("artifacts/smolvlm-lora-smoke"),
        help="Directory for the trained adapter",
    )

    parser.add_argument(
        "--shuffle",
        action="store_true",
        help="Enable deterministic dataset shuffling",
    )

    args = parser.parse_args()

    if args.samples <= 0 or args.samples % GRAD_ACCUM != 0:
        parser.error(f"--samples must be a positive multiple of {GRAD_ACCUM}")

    return args


def main() -> None:
    args = parse_args()
    output_dir = args.output_dir
    train_samples = args.samples
    if not torch.cuda.is_available():
        raise RuntimeError("CUDA is unavailable")

    if output_dir.exists():
        raise FileExistsError(f"Training output already exists: {output_dir}")

    torch.manual_seed(SEED)
    torch.cuda.reset_peak_memory_stats()

    start = perf_counter()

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

    # Target only language-model attention projections.
    target_modules = [
        name
        for name, module in base_model.named_modules()
        if isinstance(module, nn.Linear)
        and "text_model" in name.split(".")
        and name.endswith((".q_proj", ".v_proj"))
    ]

    if not target_modules:
        raise RuntimeError("No language attention modules found")

    print("Target modules:", len(target_modules))
    print("Example module:", target_modules[0])

    lora_config = LoraConfig(
        r=8,
        lora_alpha=16,
        lora_dropout=0.05,
        target_modules=target_modules,
        bias="none",
        revision=MODEL_REVISION,
    )

    model = get_peft_model(base_model, lora_config)

    model.gradient_checkpointing_enable(
        gradient_checkpointing_kwargs={
            "use_reentrant": False,
        }
    )

    model.train()
    model.print_trainable_parameters()

    trainable = [parameter for parameter in model.parameters() if parameter.requires_grad]

    optimizer = torch.optim.AdamW(
        trainable,
        lr=LEARNING_RATE,
    )

    dataset = load_dataset(
        DATASET_ID,
        revision=DATASET_REVISION,
        split="train",
        streaming=True,
    )

    if not isinstance(dataset, IterableDataset):
        raise TypeError("Expected a streaming dataset")

    if args.shuffle:
        dataset = dataset.shuffle(
            seed=SEED,
            buffer_size=64,
        )

    user_messages = [
        {
            "role": "user",
            "content": [
                {"type": "image"},
                {"type": "text", "text": PROMPT},
            ],
        }
    ]

    prompt = processor.apply_chat_template(
        user_messages,
        add_generation_prompt=True,
        tokenize=False,
    )

    processed = 0
    skipped = 0
    optimizer_steps = 0
    losses: list[float] = []

    optimizer.zero_grad(set_to_none=True)

    for sample in dataset:
        try:
            expected = parse_cord_total(sample["ground_truth"])
        except CordAnnotationError:
            skipped += 1
            continue

        target = expected.model_dump_json()
        image = sample["image"].convert("RGB")

        messages = [
            *user_messages,
            {
                "role": "assistant",
                "content": [
                    {"type": "text", "text": target},
                ],
            },
        ]

        full_text = processor.apply_chat_template(
            messages,
            add_generation_prompt=False,
            tokenize=False,
        )

        prefix_inputs = processor(
            text=prompt,
            images=[image],
            return_tensors="pt",
        )

        inputs = processor(
            text=full_text,
            images=[image],
            return_tensors="pt",
        )

        prefix_ids = prefix_inputs["input_ids"]
        full_ids = inputs["input_ids"]
        prefix_length = prefix_ids.shape[-1]

        # Verify the token boundary before masking the prompt.
        if not torch.equal(
            full_ids[:, :prefix_length],
            prefix_ids,
        ):
            raise RuntimeError("Prompt tokens do not match training prefix")

        if full_ids.shape[-1] <= prefix_length:
            raise RuntimeError("No assistant target tokens")

        labels = full_ids.clone()
        labels[:, :prefix_length] = -100
        labels[inputs["attention_mask"] == 0] = -100

        inputs = inputs.to(
            device="cuda",
            dtype=torch.bfloat16,
        )
        labels = labels.to("cuda")

        with torch.autocast(
            device_type="cuda",
            dtype=torch.bfloat16,
        ):
            outputs = model(
                **inputs,
                labels=labels,
                use_cache=False,
            )

            loss = outputs.loss

        if loss is None or not torch.isfinite(loss).item():
            raise RuntimeError("Invalid training loss")

        loss_value = loss.detach().item()
        losses.append(loss_value)

        (loss / GRAD_ACCUM).backward()

        processed += 1

        if processed % GRAD_ACCUM == 0:
            torch.nn.utils.clip_grad_norm_(
                trainable,
                max_norm=1.0,
                error_if_nonfinite=True,
            )

            optimizer.step()
            optimizer.zero_grad(set_to_none=True)
            optimizer_steps += 1

        peak_memory = torch.cuda.max_memory_allocated() / 1024**3

        print(
            f"Sample {processed:02d}/{train_samples} | "
            f"Loss: {loss_value:.4f} | "
            f"Updates: {optimizer_steps} | "
            f"Peak VRAM: {peak_memory:.3f} GiB",
            flush=True,
        )

        del inputs, outputs, loss, labels

        if processed >= train_samples:
            break

    if processed != train_samples:
        raise RuntimeError("Insufficient valid training samples")

    model.save_pretrained(
        str(output_dir),
        safe_serialization=True,
    )

    processor.save_pretrained(str(output_dir))

    torch.cuda.synchronize()

    manifest = {
        "model": MODEL_ID,
        "model_revision": MODEL_REVISION,
        "dataset": DATASET_ID,
        "dataset_revision": DATASET_REVISION,
        "split": "train",
        "prompt": PROMPT,
        "seed": SEED,
        "samples": processed,
        "requested_samples": train_samples,
        "skipped": skipped,
        "shuffle": args.shuffle,
        "shuffle_buffer_size": 64 if args.shuffle else None,
        "optimizer_steps": optimizer_steps,
        "gradient_accumulation": GRAD_ACCUM,
        "learning_rate": LEARNING_RATE,
        "lora_rank": 8,
        "lora_alpha": 16,
        "lora_dropout": 0.05,
        "target_modules": target_modules,
        "precision": "bfloat16",
        "processor_longest_edge": 1536,
        "losses": losses,
        "peak_vram_gib": (torch.cuda.max_memory_allocated() / 1024**3),
        "elapsed_seconds": perf_counter() - start,
    }

    (output_dir / "training_manifest.json").write_text(
        json.dumps(manifest, indent=2),
        encoding="utf-8",
    )

    print("\n--- Training summary ---")
    print("Samples:", processed)
    print("Skipped:", skipped)
    print("Optimizer updates:", optimizer_steps)
    print(f"Mean loss: {sum(losses) / len(losses):.4f}")
    print("Peak VRAM:", manifest["peak_vram_gib"], "GiB")
    print("Elapsed:", manifest["elapsed_seconds"], "seconds")
    print("Adapter saved:", output_dir)
    print("LoRA training smoke test: PASSED")


if __name__ == "__main__":
    main()
