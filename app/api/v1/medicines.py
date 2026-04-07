import io
from datetime import datetime
from typing import Optional

import openpyxl
from fastapi import APIRouter, Depends, File, Header, HTTPException, Query, UploadFile, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models.medecines import MedicineHistory, MedicineList
from app.schemas.medicines import MedicineIn, MedicineResponse

router = APIRouter()

REQUIRED_COLUMNS = {"medicine_name", "expiry_date", "quantity", "action"}  # action: 1=sold, 0=expired


def _parse_date(value) -> Optional[datetime]:
    """Parse a date value from Excel — handles datetime objects and common string formats."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value
    s = str(value).strip()
    if not s or s.lower() == "none":
        return None
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%m/%d/%Y", "%d-%m-%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            continue
    raise ValueError(f"Unrecognised date format: '{s}'. Use DD/MM/YYYY.")


@router.post("/medicines/upload", status_code=status.HTTP_201_CREATED)
async def upload_medicine_history(
    file: UploadFile = File(...),
    x_user_key: str = Header(..., description="Your user key"),
    db: Session = Depends(get_db),
):
    if not file.filename.endswith((".xlsx", ".xls")):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only Excel files (.xlsx, .xls) are accepted.",
        )

    contents = await file.read()
    try:
        wb = openpyxl.load_workbook(io.BytesIO(contents), data_only=True)
        ws = wb.active
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Could not parse the Excel file.",
        )

    headers = [str(cell.value).strip().lower() for cell in ws[1]]

    missing = REQUIRED_COLUMNS - set(headers)
    if missing:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Missing columns: {sorted(missing)}. Found in file: {headers}",
        )

    col = {name: idx for idx, name in enumerate(headers)}

    records = []
    errors = []

    for row_num, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        # Skip fully empty rows
        if all(v is None for v in row):
            continue

        try:
            expiry = _parse_date(row[col["expiry_date"]])

            sold = _parse_date(row[col["sold_date"]] if "sold_date" in col else None)

            records.append(MedicineHistory(
                key=x_user_key.strip().upper(),
                medicine_name=str(row[col["medicine_name"]]).strip(),
                expiry_date=expiry,
                sold_date=sold,
                quantity=int(row[col["quantity"]]),
                action=int(row[col["action"]]),  # 1=sold, 0=expired
            ))
        except Exception as e:
            errors.append({"row": row_num, "error": str(e)})

    if not records and errors:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"All rows failed to parse. First error — row {errors[0]['row']}: {errors[0]['error']}",
        )

    db.add_all(records)
    db.commit()

    return {
        "message": f"{len(records)} record(s) saved successfully.",
        "saved": len(records),
        "skipped_errors": errors,
    }


class MedicineHistoryResponse(BaseModel):
    id: int
    key: str
    medicine_name: str
    expiry_date: datetime
    sold_date: Optional[datetime]
    quantity: int
    action: int  # 1 = sold, 0 = expired
    timestamp: datetime

    class Config:
        from_attributes = True


@router.get("/medicines/history", response_model=list[MedicineHistoryResponse])
def get_medicine_history(
    limit: int = Query(default=50, le=200, description="Number of records to return"),
    offset: int = Query(default=0, ge=0, description="Number of records to skip"),
    action: Optional[int] = Query(default=None, description="Filter by action: 1=sold, 0=expired"),
    x_user_key: str = Header(..., description="Your user key"),
    db: Session = Depends(get_db),
):
    """Fetch recent medicine history for the authenticated user, newest first."""
    query = db.query(MedicineHistory).filter(MedicineHistory.key == x_user_key.strip().upper())

    if action is not None:
        query = query.filter(MedicineHistory.action == action)

    records = (
        query
        .order_by(MedicineHistory.timestamp.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return records


@router.get("/medicines/history/{medicine_key}", response_model=list[MedicineHistoryResponse])
def get_medicine_history_by_key(
    medicine_key: str,
    limit: int = Query(default=50, le=200),
    x_user_key: str = Header(..., description="Your user key"),
    db: Session = Depends(get_db),
):
    """Fetch history for a specific medicine name, scoped to the authenticated user."""
    records = (
        db.query(MedicineHistory)
        .filter(
            MedicineHistory.key == x_user_key.strip().upper(),
            MedicineHistory.medicine_name.ilike(medicine_key.strip()),
        )
        .order_by(MedicineHistory.timestamp.desc())
        .limit(limit)
        .all()
    )

    if not records:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No history found for '{medicine_key}'.",
        )

    return records


# ---------------------------------------------------------------------------
# Inventory — MedicineList
# ---------------------------------------------------------------------------

@router.post("/medicines", response_model=MedicineResponse, status_code=status.HTTP_201_CREATED)
def add_single_medicine(
    payload: MedicineIn,
    x_user_key: str = Header(..., description="Your user key"),
    db: Session = Depends(get_db),
):
    """Add a single medicine to the inventory."""
    ukey = x_user_key.strip().upper()
    if db.query(MedicineList).filter(
        MedicineList.key == ukey,
        MedicineList.medicine_name == payload.medicine_name.strip(),
    ).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Medicine '{payload.medicine_name}' already exists in your inventory.",
        )

    medicine = MedicineList(
        key=ukey,
        medicine_name=payload.medicine_name.strip(),
        expiry_date=payload.expiry_date,
        quantity=payload.quantity,
    )
    db.add(medicine)
    db.commit()
    db.refresh(medicine)
    return medicine


@router.post("/medicines/bulk", status_code=status.HTTP_201_CREATED)
async def add_medicines_bulk(
    file: UploadFile = File(...),
    x_user_key: str = Header(..., description="Your user key"),
    db: Session = Depends(get_db),
):
    """Bulk-add medicines to inventory from an Excel file.

    Expected columns: key, medicine_name, expiry_date, quantity
    """
    INVENTORY_COLUMNS = {"medicine_name", "expiry_date", "quantity"}

    if not file.filename.endswith((".xlsx", ".xls")):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only Excel files (.xlsx, .xls) are accepted.",
        )

    contents = await file.read()
    try:
        wb = openpyxl.load_workbook(io.BytesIO(contents), data_only=True)
        ws = wb.active
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Could not parse the Excel file.",
        )

    headers = [str(cell.value).strip().lower() for cell in ws[1]]
    missing = INVENTORY_COLUMNS - set(headers)
    if missing:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Missing columns: {sorted(missing)}. Found: {headers}",
        )

    col = {name: idx for idx, name in enumerate(headers)}
    records, skipped, errors = [], [], []

    for row_num, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        if all(v is None for v in row):
            continue
        try:
            ukey = x_user_key.strip().upper()
            med_name = str(row[col["medicine_name"]]).strip()

            if db.query(MedicineList).filter(
                MedicineList.key == ukey,
                MedicineList.medicine_name == med_name,
            ).first():
                skipped.append({"row": row_num, "medicine_name": med_name, "reason": "already exists"})
                continue

            records.append(MedicineList(
                key=ukey,
                medicine_name=med_name,
                expiry_date=_parse_date(row[col["expiry_date"]]),
                quantity=int(row[col["quantity"]]),
            ))
        except Exception as e:
            errors.append({"row": row_num, "error": str(e)})

    if not records and errors:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"All rows failed. First error — row {errors[0]['row']}: {errors[0]['error']}",
        )

    db.add_all(records)
    db.commit()

    return {
        "message": f"{len(records)} medicine(s) added to inventory.",
        "added": len(records),
        "skipped_duplicates": skipped,
        "errors": errors,
    }


@router.get("/medicines", response_model=list[MedicineResponse])
def get_inventory(
    limit: int = Query(default=50, le=200),
    offset: int = Query(default=0, ge=0),
    search: Optional[str] = Query(default=None, description="Search by medicine name"),
    x_user_key: str = Header(..., description="Your user key"),
    db: Session = Depends(get_db),
):
    """Fetch current medicine inventory for the authenticated user, sorted by name."""
    ukey = x_user_key.strip().upper()

    # Auto-mark any newly expired medicines before returning
    db.query(MedicineList).filter(
        MedicineList.key == ukey,
        MedicineList.is_expired == False,
        MedicineList.expiry_date < datetime.utcnow(),
    ).update({"is_expired": True}, synchronize_session=False)
    db.commit()

    query = db.query(MedicineList).filter(MedicineList.key == ukey)

    if search:
        term = f"%{search.strip().lower()}%"
        query = query.filter(MedicineList.medicine_name.ilike(term))

    return query.order_by(MedicineList.medicine_name).offset(offset).limit(limit).all()
