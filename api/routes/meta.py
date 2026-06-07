import logging
from typing import Optional
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from db.session import get_db_session
from core.db_models import Rate
from api.utils import make_response

logger = logging.getLogger(__name__)

router = APIRouter()

@router.get("/markets")
def get_markets(commodity: Optional[str] = None, db: Session = Depends(get_db_session)):
    query = db.query(Rate.market, Rate.state).distinct()
    if commodity:
        query = query.filter(Rate.commodity.ilike(f"%{commodity}%"))
    
    rows = query.order_by(Rate.market).all()
    return make_response(data=[{"market": r.market, "state": r.state} for r in rows])

@router.get("/states")
def get_states(db: Session = Depends(get_db_session)):
    rows = db.query(Rate.state).distinct().order_by(Rate.state).all()
    return make_response(data=[r.state for r in rows])
