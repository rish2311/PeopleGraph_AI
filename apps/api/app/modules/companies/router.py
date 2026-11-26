from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.db.models import Company
from app.db.session import get_db

router = APIRouter(prefix='/companies', tags=['companies'])

class CompanyOut(BaseModel):
    id: int
    name: str
    domain: str
    industry: str | None

@router.get('', response_model=list[CompanyOut])
def list_companies(db: Session = Depends(get_db)):
    return db.scalars(select(Company).order_by(Company.name).limit(100)).all()
