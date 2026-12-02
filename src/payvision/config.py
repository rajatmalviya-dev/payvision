"""Environment-based application configuration."""

from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration for PayVision."""

    model_config = SettingsConfigDict(
        env_prefix="PAYVISION_",
        env_file=".env",
        extra="ignore",
    )

    device: Literal["auto", "cpu", "cuda"] = "auto"

    adapter_dir: Path = Path("artifacts/smolvlm-lora-v1")

    release_dir: Path | None = None

    max_upload_bytes: int = Field(
        default=10 * 1024 * 1024,
        gt=0,
    )

    max_image_pixels: int = Field(
        default=12_000_000,
        gt=0,
    )

    upload_timeout_seconds: float = Field(
        default=15.0,
        gt=0,
    )
