from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.auth import router as auth_router
from app.api.v1.medicines import router as medicines_router
from app.db.database import Base, engine
import app.models.user       # noqa: F401
import app.models.medecines  # noqa: F401

Base.metadata.create_all(bind=engine)

app = FastAPI(title="Dashboarx API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # tighten this to your frontend URL in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router, prefix="/api/v1", tags=["Auth"])
app.include_router(medicines_router, prefix="/api/v1", tags=["Medicines"])
