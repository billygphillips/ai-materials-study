"""Shared base class for every model in the engine."""

from pydantic import BaseModel, ConfigDict


class FrozenModel(BaseModel):
    """Unknown fields are errors, and instances are read-only once built."""

    model_config = ConfigDict(extra="forbid", frozen=True)
