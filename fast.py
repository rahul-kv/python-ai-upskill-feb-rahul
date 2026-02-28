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
from db.dependencies import get_db
from schemas.user import CreateUserInput, UserLoginInput, Token, GetUserResponse
from db.models import User
from utils.auth import hash_password, verify_password, create_access_token, get_current_user

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:8001"],
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.post("/signup")
def signup(user: CreateUserInput, db: Session = Depends(get_db)):
    logger.info(f"Signup attempt for email: {user.email}")
    
    db_user = db.query(User).filter(User.email == user.email).first()
    if db_user:
        logger.warning(f"Email {user.email} already registered")
        raise HTTPException(status_code=400, detail="Email already registered")

    hashed_password = hash_password(user.password)
    
    new_user = User(name=user.name, email=user.email, password_hash=hashed_password)
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    logger.info(f"User created: {new_user.email}")
    return {"message": "User created", "user": {"name": new_user.name, "email": new_user.email}}

@app.post("/login", response_model=Token)
def login(user: UserLoginInput, db: Session = Depends(get_db)):
    logger.info(f"Login attempt for email: {user.email}")

    db_user = db.query(User).filter(User.email == user.email).first()
    if not db_user or not verify_password(user.password, db_user.password_hash):
        logger.warning(f"Invalid credentials for email: {user.email}")
        raise HTTPException(status_code=401, detail="Invalid credentials")
    
    access_token = create_access_token(data={"sub": db_user.id})
    logger.info(f"Login successful for email: {user.email}")
    return {"access_token": access_token, "token_type": "bearer"}

@app.get("/profile", response_model=GetUserResponse)
def get_profile(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    logger.info(f"Fetching profile for user: {current_user.email}")

    # Returning the current user
    return current_user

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