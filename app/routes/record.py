from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from typing import List
from app.dependencies import get_db, get_current_user
from app.schemas.record import CreateRecordInput, CreateRecordResponse
from app.db.models import Record, User
from app.logging_config import logger

router = APIRouter()

@router.post("/", response_model=CreateRecordResponse)
def add_record(
    record: CreateRecordInput,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    db_record = Record(
        date=record.date,
        metric=record.metric,
        value=record.value,
        file_id=record.file_id,
        user_id=current_user.id
    )
    db.add(db_record)
    db.commit()
    db.refresh(db_record)
    logger.info(f"Added {record.metric} record for user: {current_user.id}")
    return db_record

@router.get("/", response_model=List[CreateRecordResponse])
def get_records(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    records = (
        db.query(Record)
        .filter(Record.user_id == current_user.id)
        .order_by(Record.date)
        .all()
    )
    return records