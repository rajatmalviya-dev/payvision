"""PayVision receipt extraction demonstration frontend."""

import os
from time import perf_counter

import httpx
import streamlit as st

from payvision.inference_policy import ExtractionDecision

API_URL = os.getenv(
    "PAYVISION_API_URL",
    "http://127.0.0.1:8000",
).rstrip("/")

MAX_UPLOAD_BYTES = 5 * 1024 * 1024

TIMEOUT = httpx.Timeout(
    120.0,
    connect=5.0,
)


def render_benchmark() -> None:
    """Display frozen held-out evaluation results."""

    st.subheader("Model evaluation")

    st.caption("CORD-v2 held-out test split: 95 eligible receipts out of 100.")

    ocr, pretrained, finetuned = st.columns(3)

    ocr.metric(
        "Tesseract OCR",
        "15.79%",
    )

    pretrained.metric(
        "Pretrained VLM",
        "72.63%",
    )

    finetuned.metric(
        "Fine-tuned VLM",
        "87.37%",
        delta="+14.74 pp",
    )

    with st.expander("Evaluation details"):
        st.markdown(
            """
            | Model | Correct | Eligible |
            |---|---:|---:|
            | OCR | 15 | 95 |
            | Pretrained VLM | 69 | 95 |
            | Fine-tuned VLM | 83 | 95 |

            **Agreement-checked policy**

            - Coverage: 78.95%
            - Accuracy among accepted candidates: 89.33%
            - Review required: 20 of 95 receipts
            - Incorrect accepted candidates: 8

            These are dataset-level measurements,
            not confidence scores for individual receipts.
            """
        )


def render_decision(
    decision: ExtractionDecision,
    latency: float,
    request_id: str,
) -> None:
    """Present a candidate or review decision."""

    if decision.status == "candidate" and decision.total is not None:
        st.metric(
            "Extracted receipt total",
            format(decision.total, ",f"),
        )

        st.warning(
            "Unverified candidate. Confirm against the original receipt before financial use."
        )

    else:
        st.warning("Manual review required. No amount has been accepted.")

    st.caption(f"End-to-end API latency: {latency:.2f}s")

    if request_id:
        st.caption(f"Request ID: {request_id}")

    with st.expander("Structured API response"):
        st.json(decision.model_dump(mode="json"))


def main() -> None:
    """Render the demonstration interface."""

    st.set_page_config(
        page_title="PayVision",
        page_icon="🧾",
        layout="wide",
    )

    st.title("PayVision")

    st.markdown("Multimodal AI for structured payment evidence extraction.")

    st.caption("SmolVLM-500M · LoRA · PyTorch · FastAPI")

    with st.sidebar:
        st.header("Inference settings")

        mode = st.radio(
            "Extraction mode",
            options=[
                "standard",
                "agreement_checked",
            ],
            format_func=lambda value: (
                "Standard extraction" if value == "standard" else "Agreement-checked extraction"
            ),
        )

        if mode == "standard":
            st.info("Uses the fine-tuned model for a single extraction.")
        else:
            st.info(
                "Compares the fine-tuned and "
                "pretrained model predictions. "
                "Disagreements require review."
            )

        st.divider()

        st.caption(
            "Research demonstration only. "
            "Use public or synthetic receipts. "
            "Do not upload real customer payment data."
        )

    render_benchmark()

    st.divider()

    st.subheader("Receipt extraction")

    uploaded = st.file_uploader(
        "Upload a receipt image",
        type=["png", "jpg", "jpeg"],
        accept_multiple_files=False,
        help="PNG or JPEG, maximum 5 MiB.",
    )

    if uploaded is None:
        st.info("Upload a receipt to begin extraction.")
        return

    image_bytes = uploaded.getvalue()

    if len(image_bytes) > MAX_UPLOAD_BYTES:
        st.error("The image exceeds the 5 MiB upload limit.")
        return

    if not st.button(
        "Extract receipt total",
        type="primary",
    ):
        return

    start = perf_counter()

    try:
        with (
            st.spinner("Running multimodal inference..."),
            httpx.Client(
                timeout=TIMEOUT,
                trust_env=False,
            ) as client,
        ):
            response = client.post(
                f"{API_URL}/v1/receipts/extract",
                params={"mode": mode},
                content=image_bytes,
                headers={
                    "Content-Type": uploaded.type,
                },
            )

    except httpx.TimeoutException:
        st.error("The inference request timed out. Please try again later.")
        return

    except httpx.RequestError:
        st.error("The inference service is unavailable. Check that the API is running.")
        return

    latency = perf_counter() - start

    if response.status_code == 503:
        st.warning("The inference service is busy. Wait before submitting another request.")
        return

    if response.status_code in {400, 413, 415, 422}:
        st.error("The receipt was rejected by the API input validation checks.")
        return

    if response.status_code != 200:
        st.error(f"Inference failed: HTTP {response.status_code}.")
        return

    try:
        decision = ExtractionDecision.model_validate(response.json())

    except ValueError:
        st.error("The API returned an invalid response.")
        return

    image_column, result_column = st.columns(2)

    with image_column:
        st.subheader("Receipt evidence")
        st.image(
            image_bytes,
            caption="Submitted receipt",
        )

    with result_column:
        st.subheader("Extraction result")

        render_decision(
            decision=decision,
            latency=latency,
            request_id=response.headers.get(
                "X-Request-ID",
                "",
            ),
        )


if __name__ == "__main__":
    main()
