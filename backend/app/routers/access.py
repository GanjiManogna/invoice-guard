from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.security import login, logout, production_request

router = APIRouter(prefix="/api/access", tags=["demo access"])


class AccessCode(BaseModel):
    code: str = Field(min_length=1, max_length=256, repr=False)


@router.get("/status")
def status():
    return {"required": settings.invoiceguard_mode != "development"}


@router.post("/login")
def sign_in(body: AccessCode, request: Request, db: Session = Depends(get_db)):
    production_request(request)
    return login(db, body.code)


@router.post("/logout")
def sign_out(request: Request, db: Session = Depends(get_db)):
    logout(request, db)
    return {"status": "signed_out"}
