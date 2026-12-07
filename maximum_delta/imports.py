from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, AwareDatetime


class ImportRow(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    kind: Literal[
        "instrument",
        "price",
        "fundamental",
        "document",
        "evidence",
        "event",
        "benchmark",
        "membership",
        "corporate_action",
    ]
    key: str
    data: dict
    event_time: AwareDatetime
    published_time: AwareDatetime
    effective_time: AwareDatetime
    source: str = Field(min_length=1)
    revision: int = Field(1, ge=1)
