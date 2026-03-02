from uuid import UUID
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.db.models import Record
from app.schemas.record import CreateRecordInput

async def create(db: AsyncSession, user_id: UUID, record: CreateRecordInput) -> Record:
    db_record = Record(
        user_id=user_id,
        date=record.date,
        metric=record.metric,
        value=record.value
    )
    db.add(db_record)
    await db.commit()
    await db.refresh(db_record)
    return db_record

async def get_by_user(db: AsyncSession, user_id: UUID) -> list[Record]:
    stmt = select(Record).where(Record.user_id == user_id)
    result = await db.execute(stmt)
    return list(result.scalars().all())