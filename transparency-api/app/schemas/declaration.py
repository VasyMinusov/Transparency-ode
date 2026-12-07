"""Схемы деклараций: суммы, провенанс и гипотезы расхождений."""
from pydantic import BaseModel, ConfigDict, Field


class DeclarationFinding(BaseModel):
    code: str
    title: str
    severity: str
    description: str
    law_refs: list[str]
    action: str
    methodology: str


class DeclarationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    person_external_id: str
    person_name: str
    year: int
    income_total: float
    expenses_total: float
    property_value: float
    liabilities_total: float
    data_source: str
    attributes: dict
    findings: list[DeclarationFinding] = Field(default_factory=list)
