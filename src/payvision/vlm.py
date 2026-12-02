"""Reusable CPU/GPU inference engine for payment receipts."""

from pathlib import Path
from threading import Lock
from typing import Any, Literal

import torch
from peft import PeftModel
from PIL import Image
from transformers import AutoModelForMultimodalLM, AutoProcessor

from payvision.inference_policy import (
    ExtractionDecision,
    InferenceMode,
    decide_extraction,
)
from payvision.model_contract import (
    MAX_NEW_TOKENS,
    MODEL_ID,
    MODEL_REVISION,
    PROCESSOR_LONGEST_EDGE,
    PROMPT,
    SIMPLE_PROMPT,
    parse_prediction,
    parse_simple_prediction,
)
from payvision.model_integrity import (
    verify_adapter,
    verify_model_release,
)

DevicePreference = Literal["auto", "cpu", "cuda"]


class ReceiptInferenceEngine:
    """Load and reuse a single foundation model and LoRA adapter."""

    def __init__(
        self,
        adapter_dir: Path,
        *,
        device: DevicePreference = "auto",
        release_dir: Path | None = None,
    ) -> None:
        offline = release_dir is not None

        if release_dir is not None:
            verify_model_release(release_dir)

            model_source = str(release_dir / "base-model")
            adapter_dir = release_dir / "adapter"
            revision = None
        else:
            verify_adapter(adapter_dir)

            model_source = MODEL_ID
            revision = MODEL_REVISION

        if device == "auto":
            device = "cuda" if torch.cuda.is_available() else "cpu"

        if device == "cuda" and not torch.cuda.is_available():
            raise RuntimeError("CUDA requested but unavailable")

        self._device = torch.device(device)

        self._dtype = (
            torch.bfloat16 if device == "cuda" and torch.cuda.is_bf16_supported() else torch.float32
        )

        self._lock = Lock()

        self._processor: Any = AutoProcessor.from_pretrained(
            model_source,
            revision=revision,
            local_files_only=offline,
            trust_remote_code=False,
            size={"longest_edge": PROCESSOR_LONGEST_EDGE},
        )

        base_model = AutoModelForMultimodalLM.from_pretrained(
            model_source,
            revision=revision,
            local_files_only=offline,
            dtype=self._dtype,
            attn_implementation="sdpa",
            use_safetensors=True,
            trust_remote_code=False,
        ).to(self._device)

        self._model: Any = PeftModel.from_pretrained(
            base_model,
            str(adapter_dir),
            is_trainable=False,
            local_files_only=offline,
        )

        self._model.eval()

        self._strict_prompt = self._build_prompt(PROMPT)
        self._simple_prompt = self._build_prompt(SIMPLE_PROMPT)

    @property
    def device(self) -> str:
        """Return the selected execution device."""

        return str(self._device)

    @property
    def precision(self) -> str:
        """Return the model execution precision."""

        return str(self._dtype).removeprefix("torch.")

    def _build_prompt(self, instruction: str) -> str:
        messages = [
            {
                "role": "user",
                "content": [
                    {"type": "image"},
                    {"type": "text", "text": instruction},
                ],
            }
        ]

        return self._processor.apply_chat_template(
            messages,
            add_generation_prompt=True,
            tokenize=False,
        )

    def _generate(
        self,
        image: Image.Image,
        prompt: str,
    ) -> str:
        inputs = self._processor(
            text=prompt,
            images=[image],
            return_tensors="pt",
        ).to(
            device=self._device,
            dtype=self._dtype,
        )

        with torch.inference_mode():
            generated = self._model.generate(
                **inputs,
                max_new_tokens=MAX_NEW_TOKENS,
                do_sample=False,
            )

        input_length = inputs["input_ids"].shape[-1]

        return self._processor.batch_decode(
            generated[:, input_length:],
            skip_special_tokens=True,
        )[0].strip()

    def extract(
        self,
        image: Image.Image,
        *,
        mode: InferenceMode = "standard",
    ) -> ExtractionDecision:
        """Extract a candidate total or request human review."""

        if mode not in ("standard", "agreement_checked"):
            raise ValueError(f"Unsupported inference mode: {mode}")

        image = image.convert("RGB")

        # Adapter switching changes shared model state.
        # Protect the entire inference transaction.
        with self._lock:
            primary_response = self._generate(
                image,
                self._strict_prompt,
            )

            primary, _ = parse_prediction(primary_response)

            if mode == "standard" or primary is None:
                return decide_extraction(
                    mode=mode,
                    primary=primary,
                )

            # Reuse the foundation model without LoRA weights.
            with self._model.disable_adapter():
                secondary_response = self._generate(
                    image,
                    self._simple_prompt,
                )

            secondary, _ = parse_simple_prediction(secondary_response)

            return decide_extraction(
                mode=mode,
                primary=primary,
                secondary=secondary,
            )
