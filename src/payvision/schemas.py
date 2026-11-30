from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class ReceiptTotal(BaseModel):
    """Validated monetary total extracted from a purchase receipt."""

    model_config = ConfigDict(extra="forbid")

    total: Decimal = Field(
        ge=0,
        allow_inf_nan=False,
        description="Non-negative monetary total of a purchase receipt",
    )
