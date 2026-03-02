from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from app.schemas.user import CreateUserInput, UserLoginInput, GetUserResponse, Token
from app.repositories import user as user_repo
from app.utils.auth import hash_password, verify_password, create_access_token

async def signup(db: AsyncSession, user_data: CreateUserInput) -> dict:
    if await user_repo.get_by_email(db, user_data.email):
        raise HTTPException(status_code=400, detail="Email already registered")
    
    hashed = hash_password(user_data.password)
    user = await user_repo.create(db, user_data.name, user_data.email, hashed)
    
    return {
        "message": "User created",
        "user": GetUserResponse.model_validate(user)
    }

async def login(db: AsyncSession, user_data: UserLoginInput) -> Token:
    user = await user_repo.get_by_email(db, user_data.email)
    if not user or not verify_password(user_data.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    
    token = create_access_token(data={"sub": str(user.id)})
    return Token(access_token=token, token_type="bearer")