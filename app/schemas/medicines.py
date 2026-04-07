from datetime import datetime
from typing import Optional
from pydantic import BaseModel


class MedicineIn(BaseModel):
    medicine_name: str
    expiry_date: datetime
    quantity: int


class MedicineResponse(BaseModel):
    id: int
    key: str
    medicine_name: str
    expiry_date: datetime
    quantity: int
    is_expired: bool
    created_at: Optional[datetime]

    class Config:
        from_attributes = True
