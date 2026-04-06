from sqlalchemy import Column, Integer, String, DateTime, func

from app.db.database import Base


class MedicineList(Base):
    __tablename__ = "medicines"

    key = Column(String, unique=True, index=True, nullable=False)
    medicine_name = Column(String, nullable=False)
    expiry_date = Column(DateTime, nullable=False)
    quantity = Column(Integer, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())