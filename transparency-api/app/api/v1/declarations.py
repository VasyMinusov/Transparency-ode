"""Декларации: синтетические строки и гипотезы расхождений для проверки."""
from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.models.declaration import Declaration
from app.schemas.declaration import DeclarationFinding, DeclarationOut
from app.services.declarations import findings

router = APIRouter(prefix="/api/v1", tags=["declarations"])


def _out(row: Declaration) -> DeclarationOut:
    model = DeclarationOut.model_validate(row)
    model.findings = [DeclarationFinding(**finding) for finding in findings(row)]
    return model


@router.get("/declarations", response_model=list[DeclarationOut])
async def list_declarations(
    response: Response,
    year: int | None = None,
    q: str | None = None,
    limit: int = 200,
    offset: int = 0,
    session: AsyncSession = Depends(get_session),
):
    stmt = select(Declaration)
    if year is not None:
        stmt = stmt.where(Declaration.year == year)
    rows = (await session.execute(stmt)).scalars().all()
    if q:
        needle = q.strip().casefold()
        rows = [row for row in rows
                if needle in row.person_name.casefold()
                or needle in row.person_external_id.casefold()]
    total = len(rows)
    response.headers["X-Total-Count"] = str(total)
    rows = rows[offset:offset + min(limit, 1000)]
    return [_out(row) for row in rows]


@router.get("/declarations/years")
async def declaration_years(session: AsyncSession = Depends(get_session)):
    rows = (await session.execute(
        select(Declaration.year, func.count(Declaration.id))
        .group_by(Declaration.year).order_by(Declaration.year.desc())
    )).all()
    return {"years": [{"year": year, "count": count} for year, count in rows]}


@router.get("/declarations/{declaration_id}", response_model=DeclarationOut)
async def get_declaration(declaration_id: int,
                          session: AsyncSession = Depends(get_session)):
    row = (
        await session.execute(select(Declaration).where(Declaration.id == declaration_id))
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Declaration not found")
    return _out(row)
