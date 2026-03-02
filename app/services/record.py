from sqlalchemy.ext.asyncio import AsyncSession
from app.schemas.record import CreateRecordInput, CreateRecordResponse
from app.repositories import record as record_repo
from app.db.models import User
from typing import List

async def add_record(
    db: AsyncSession,
    user: User,
    record: CreateRecordInput
) -> CreateRecordResponse:
    db_record = await record_repo.create(db, user.id, record)
    return CreateRecordResponse.model_validate(db_record)

async def get_user_records(
    db: AsyncSession,
    user: User
) -> List[CreateRecordResponse]:
    records = await record_repo.get_by_user(db, user.id)
    return [CreateRecordResponse.model_validate(record) for record in records]