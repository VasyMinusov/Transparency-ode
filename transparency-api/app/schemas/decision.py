"""Схемы журнала решений."""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator

DecisionStatus = Literal["new", "in_review", "confirmed", "rejected"]


class DecisionIn(BaseModel):
    entity_id: int
    signal_key: str = ""
    rule: str = ""
    author: str = Field(default="", max_length=120)
    # Новый интерфейс: status. Старый: decision. Принимаем оба.
    status: DecisionStatus | None = None
    decision: Literal["confirmed", "rejected"] | None = None
    comment: str = Field(default="", max_length=4000)

    @model_validator(mode="after")
    def decision_or_status(self):
        if self.status is None and self.decision is None:
            raise ValueError("укажите status или decision")
        if self.status is None:
            self.status = self.decision
        if self.decision is None:
            self.decision = "confirmed" if self.status == "confirmed" else "rejected"
        return self


class DecisionOut(BaseModel):
    id: int
    entity_id: int
    signal_key: str = ""
    rule: str = ""
    author: str = ""
    decision: str
    status: str
    comment: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
