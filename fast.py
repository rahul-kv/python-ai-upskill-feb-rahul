from fastapi import FastAPI, Depends, Query, Request, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from db.session import SessionLocal, Base, engine
from db.models import Record
from typing import List
import logging
from datetime import datetime
from schemas.record import CreateRecordInput, CreateRecordResponse
from pydantic import ValidationError

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:8001"],
    allow_methods=["*"],
    allow_headers=["*"],
)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

@app.post("/records")
async def add_health_record(request: Request, db: Session = Depends(get_db)):
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Request body is not valid JSON")
    try:
        record = CreateRecordInput(**body)
    except ValidationError as err:
        raise HTTPException(status_code=422, detail=err.errors())
    logger.info(f"Saving record: {record}")
    try:
        db_record = Record(date=record.date, hb=record.hb)
        db.add(db_record)
        db.commit()
    except Exception as err:
        db.rollback()
        logger.error(f"Failed to save record: {err}")
        raise HTTPException(status_code=500, detail="Failed to save record")
    return {"message": "Saved", "date": str(record.date), "hb": record.hb}

@app.get("/records", response_model=List[CreateRecordResponse])
def get_records(skip: int = 0, limit: int = 10, db: Session = Depends(get_db)):
    logger.info(f"Fetching observations: skip={skip}, limit={limit}")
    try:
        results = db.query(Record).order_by(Record.date).offset(skip).limit(limit).all()
    except Exception as err:
        logger.error(f"Failed to fetch records: {err}")
        raise HTTPException(status_code=500, detail="Failed to fetch records")
    logger.info(f"Returned {len(results)} rows")
    return results