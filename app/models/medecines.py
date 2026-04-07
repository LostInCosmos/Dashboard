from sqlalchemy import Boolean, Column, Integer, String, DateTime, func

from app.db.database import Base


class MedicineList(Base):
    __tablename__ = "medicines"

    id = Column(Integer, primary_key=True, index=True)
    key = Column(String, unique=False, index=True, nullable=False)
    medicine_name = Column(String, nullable=False)
    expiry_date = Column(DateTime, nullable=False)
    quantity = Column(Integer, nullable=False)
    is_expired = Column(Boolean, nullable=False, default=False, server_default="false")
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class MedicineHistory(Base):
    __tablename__ = "medicine_history"

    id = Column(Integer, primary_key=True, index=True)
    key = Column(String, index=True, nullable=False)
    medicine_name = Column(String, nullable=False)
    expiry_date = Column(DateTime, nullable=False)
    sold_date = Column(DateTime, nullable=True)
    quantity = Column(Integer, nullable=False)
    action = Column(Integer, nullable=False)  # 1 = sold, 0 = expired
    timestamp = Column(DateTime(timezone=True), server_default=func.now())