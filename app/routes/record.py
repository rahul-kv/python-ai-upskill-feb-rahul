from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List
from app.core.dependencies import get_db, get_current_user
from app.schemas.record import CreateRecordInput, CreateRecordResponse
from app.db.models import User
from app.services import record as record_service
from app.core.logging_config import logger

router = APIRouter()

@router.post("/", response_model=CreateRecordResponse)
async def add_record(
    record: CreateRecordInput,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
) -> CreateRecordResponse:
    logger.info(f"Adding {record.metric} record for user {current_user.id}")
    return await record_service.add_record(db, current_user, record)

@router.get("/", response_model=List[CreateRecordResponse])
async def get_records(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
) -> List[CreateRecordResponse]:
    logger.info(f"Fetching records for user {current_user.id}")
    return await record_service.get_user_records(db, current_user)