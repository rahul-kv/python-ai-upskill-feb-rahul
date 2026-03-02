from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from typing import List
from app.core.dependencies import get_db, get_current_user
from app.schemas.record import CreateRecordInput, CreateRecordResponse
from app.db.models import User
from app.services import record as record_service
from app.core.logging_config import logger

router = APIRouter()

@router.post("/", response_model=CreateRecordResponse)
def add_record(
    record: CreateRecordInput,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    logger.info(f"Adding {record.metric} record for user {current_user.id}")
    return record_service.add_record(db, current_user, record)


@router.get("/", response_model=List[CreateRecordResponse])
def get_records(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    return record_service.list_records(db, current_user)