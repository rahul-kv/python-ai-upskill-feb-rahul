from pydantic import BaseModel, Field
from datetime import date as DateType

class CreateRecordInput(BaseModel):
    date: DateType
    hb: float = Field(..., ge=12.0, le=17.0)

class CreateRecordResponse(BaseModel):
    date: DateType
    hb: float