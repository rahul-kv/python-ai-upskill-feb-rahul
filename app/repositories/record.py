from sqlalchemy.orm import Session
from typing import List
from app.db.models import Record
from app.schemas.record import CreateRecordInput

def create_record(db: Session, user_id: str, record_data: CreateRecordInput) -> Record:
    record = Record(
        date=record_data.date,
        metric=record_data.metric,
        value=record_data.value,
        file_id=record_data.file_id,
        user_id=user_id
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record

def get_records_for_user(db: Session, user_id: str) -> List[Record]:
    return (
        db.query(Record)
        .filter(Record.user_id == user_id)
        .order_by(Record.date)
        .all()
    )