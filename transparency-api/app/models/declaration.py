"""Синтетические декларации о доходах, имуществе и обязательствах.

Реальная декларационная база не подключена. Любые расхождения — гипотезы
для проверки человеком, не выводы и не юридическая квалификация.
"""
from sqlalchemy import JSON, Float, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.entity import Base


class Declaration(Base):
    __tablename__ = "declarations"
    __table_args__ = (
        UniqueConstraint("person_external_id", "year", name="uq_declaration_person_year"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    person_external_id: Mapped[str] = mapped_column(String, index=True)
    person_name: Mapped[str] = mapped_column(String, index=True)
    year: Mapped[int] = mapped_column(Integer, index=True)
    income_total: Mapped[float] = mapped_column(Float, default=0.0)
    expenses_total: Mapped[float] = mapped_column(Float, default=0.0)
    property_value: Mapped[float] = mapped_column(Float, default=0.0)
    liabilities_total: Mapped[float] = mapped_column(Float, default=0.0)
    attributes: Mapped[dict] = mapped_column(JSON, default=dict)
    data_source: Mapped[str] = mapped_column(String, default="declarations_mock")
