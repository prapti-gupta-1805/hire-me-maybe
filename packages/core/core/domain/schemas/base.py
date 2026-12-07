from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field


class Schema(BaseModel):
    """Base for every model stored in a JSONB column.

    extra="forbid": an unexpected key is an error, not silently kept. That catches typos
    like {"curency": "USD"} on write instead of months later when something reads it.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)


Score01 = Annotated[float, Field(ge=0, le=1)]
"""A number from 0 to 1 (scores, confidences)."""

CountryCode = Annotated[str, Field(pattern=r"^[A-Z]{2}$")]
"""ISO 3166-1 alpha-2 country code, e.g. "US", "IN"."""

CurrencyCode = Annotated[str, Field(pattern=r"^[A-Z]{3}$")]
"""ISO 4217 currency code, e.g. "USD", "INR"."""
