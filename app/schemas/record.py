from pydantic import BaseModel, Field, ConfigDict
from datetime import date as DateType
from typing import Optional

class CreateRecordInput(BaseModel):
    date: DateType
    metric: str = Field(..., example="hb")
    value: float = Field(..., ge=12.0, le=17.0)
    file_id: Optional[str] = None

class CreateRecordResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    date: DateType
    metric: str
    value: float
    file_id: Optional[str]