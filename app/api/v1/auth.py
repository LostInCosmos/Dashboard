from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
import secrets
import string

from app.core.security import hash_password, verify_password
from app.db.database import get_db
from app.models.user import User
from app.schemas.auth import AuthenticateRequest, AuthResponse, RegisterRequest

router = APIRouter()


def _generate_key() -> str:
    """Generate a unique 8-character alphanumeric key."""
    alphabet = string.ascii_uppercase + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(8))


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    if db.query(User).filter(User.email == payload.email).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered.",
        )

    # Generate a unique 8-char key
    while True:
        key = _generate_key()
        if not db.query(User).filter(User.key == key).first():
            break

    user = User(
        name=payload.name,
        email=payload.email,
        hashed_password=hash_password(payload.password),
        key=key,
    )
    db.add(user)
    db.commit()

    return AuthResponse(message="User registered successfully.", email=payload.email, key=key)


@router.post("/authenticate", response_model=AuthResponse)
def authenticate(payload: AuthenticateRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email).first()

    if not user or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    return AuthResponse(message="Authenticated successfully.", email=payload.email, key=user.key)
