"""Evaluate pretrained SmolVLM on local training previews."""

import json
import re
from pathlib import Path
from time import perf_counter

import torch
from huggingface_hub import HfApi
from PIL import Image
from transformers import AutoModelForMultimodalLM, AutoProcessor

from payvision.cord import parse_cord_total
from payvision.schemas import ReceiptTotal

MODEL_ID = "HuggingFaceTB/SmolVLM-500M-Instruct"
PREVIEW_DIR = Path("outputs/cord-preview")

PROMPT = (
    "Read the receipt image and extract the final grand total. "
    "Do not return the subtotal, tax, cash tendered or change. "
    "Return only a JSON object with one key named total. "
    "The total must be a string containing digits and an optional "
    "decimal point, without currency symbols or thousands separators. "
    'If the total cannot be read, return {"total": null}. '
    "Do not guess or provide explanations."
)

CANONICAL_AMOUNT = re.compile(r"[0-9]+(?:\.[0-9]{1,2})?")


def parse_prediction(
    text: str,
) -> tuple[ReceiptTotal | None, str]:
    """Validate the generated JSON without guessing missing values."""

    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        return None, "INVALID_JSON"

    if not isinstance(payload, dict) or set(payload) != {"total"}:
        return None, "INVALID_SCHEMA"

    value = payload["total"]

    if value is None:
        return None, "ABSTAINED"

    if not isinstance(value, str):
        return None, "INVALID_AMOUNT"

    if CANONICAL_AMOUNT.fullmatch(value) is None:
        return None, "INVALID_AMOUNT"

    return ReceiptTotal.model_validate(payload), "VALID"


def main() -> None:
    if not torch.cuda.is_available():
        raise RuntimeError("CUDA is unavailable")

    image_paths = sorted(PREVIEW_DIR.glob("receipt_*.png"))

    if not image_paths:
        raise RuntimeError("No receipt preview images found")

    revision = HfApi().model_info(MODEL_ID).sha

    if revision is None:
        raise RuntimeError("Could not resolve model revision")

    print("Model:", MODEL_ID)
    print("Revision:", revision)
    print("GPU:", torch.cuda.get_device_name(0))

    torch.cuda.reset_peak_memory_stats()

    start = perf_counter()

    processor = AutoProcessor.from_pretrained(
        MODEL_ID,
        revision=revision,
        trust_remote_code=False,
        size={"longest_edge": 1536},
    )

    model = AutoModelForMultimodalLM.from_pretrained(
        MODEL_ID,
        revision=revision,
        dtype=torch.bfloat16,
        attn_implementation="sdpa",
        use_safetensors=True,
        trust_remote_code=False,
    ).to("cuda")

    model.eval()
    torch.cuda.synchronize()

    print(f"Model load time: {perf_counter() - start:.3f}s")
    print(f"Parameters: {sum(p.numel() for p in model.parameters()):,}")

    messages = [
        {
            "role": "user",
            "content": [
                {"type": "image"},
                {"type": "text", "text": PROMPT},
            ],
        }
    ]

    prompt = processor.apply_chat_template(
        messages,
        add_generation_prompt=True,
        tokenize=False,
    )

    correct = 0
    incorrect = 0
    abstained = 0
    invalid = 0
    total_latency = 0.0

    for image_path in image_paths:
        parsed = json.loads(image_path.with_suffix(".json").read_text(encoding="utf-8"))

        expected = parse_cord_total(json.dumps({"gt_parse": parsed}))

        torch.cuda.synchronize()
        torch.cuda.reset_peak_memory_stats()
        start = perf_counter()

        with Image.open(image_path) as image:
            inputs = processor(
                text=prompt,
                images=[image.convert("RGB")],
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

        prediction, status = parse_prediction(response)

        torch.cuda.synchronize()
        latency = perf_counter() - start
        total_latency += latency

        peak_memory = torch.cuda.max_memory_allocated() / 1024**3

        print(f"\n--- {image_path.name} ---")
        print("Expected:", expected.total)
        print("Raw response:", repr(response))
        print(
            "Predicted:",
            prediction.total if prediction else None,
        )
        print(f"Latency: {latency:.3f}s")
        print(f"Peak allocated VRAM: {peak_memory:.3f} GiB")

        if status == "ABSTAINED":
            abstained += 1

        elif prediction is None:
            invalid += 1

        elif prediction.total == expected.total:
            correct += 1
            status = "CORRECT"

        else:
            incorrect += 1
            status = "INCORRECT"

        print("Result:", status)

        del inputs, generated

    count = len(image_paths)

    print("\n--- VLM preview report ---")
    print("Receipts:", count)
    print("Correct:", correct)
    print("Incorrect:", incorrect)
    print("Abstained:", abstained)
    print("Invalid outputs:", invalid)
    print(f"Exact match accuracy: {correct / count:.2%}")
    print(f"Extraction coverage: {(correct + incorrect) / count:.2%}")
    print(f"Mean latency: {total_latency / count:.3f}s")


if __name__ == "__main__":
    main()
