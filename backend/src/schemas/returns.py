from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.domain.inputs import Barcode, Code

MAX_RANGE_SPAN = 10_000


class ReturnCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    handheld: Code
    first: Barcode
    last: Barcode

    @model_validator(mode="after")
    def interval(self):
        if self.first > self.last:
            raise ValueError("range endpoints must be ordered")
        if self.last - self.first + 1 > MAX_RANGE_SPAN:
            raise ValueError(f"returned range may span at most {MAX_RANGE_SPAN} numbers")
        return self


class SubmissionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    source: Literal["ledger", "register"]
    batch_no: str = Field(min_length=1, max_length=64)
    numbers: Annotated[list[Barcode], Field(max_length=MAX_RANGE_SPAN)]

    @model_validator(mode="after")
    def unique_numbers(self):
        if len(set(self.numbers)) != len(self.numbers):
            raise ValueError("submission contains duplicate numbers")
        return self


class AllocationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    label: str = Field(min_length=1, max_length=100)
    count: Annotated[int, Field(ge=1, le=1000)]
