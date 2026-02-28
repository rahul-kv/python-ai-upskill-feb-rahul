from pydantic import BaseModel
import uuid

class CreateUserInput(BaseModel):
    name: str
    email: str
    password: str

class GetUserResponse(BaseModel):
    id: uuid.UUID
    name: str
    email: str

class UserLoginInput(BaseModel):
    email: str
    password: str

class Token(BaseModel):
    access_token: str
    token_type: str