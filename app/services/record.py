from sqlalchemy.orm import Session
from app.db.models import User, Record
from app.schemas.record import CreateRecordInput
from app.repositories import record as record_repository

def add_record(db: Session, user: User, record_data: CreateRecordInput) -> Record:
    return record_repository.create_record(db, user.id, record_data)

def list_records(db: Session, user: User):
    return record_repository.get_records_for_user(db, user.id)