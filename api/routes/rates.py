import logging
from typing import Optional
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from db.session import get_db_session
from core.db_models import Rate
from api.utils import make_response

logger = logging.getLogger(__name__)

router = APIRouter()

@router.get("/rates")
def get_rates(
    commodity: Optional[str] = None,
    market: Optional[str] = None,
    date: Optional[str] = None,
    state: Optional[str] = None,
    limit: int = 100,
    db: Session = Depends(get_db_session)
):
    query = db.query(Rate)
    
    if commodity:
        query = query.filter(Rate.commodity.ilike(f"%{commodity}%"))
    if market:
        query = query.filter(Rate.market.ilike(f"%{market}%"))
    if date:
        query = query.filter(Rate.date == date)
    if state:
        query = query.filter(Rate.state.ilike(f"%{state}%"))
        
    rows = query.order_by(Rate.date.desc()).limit(limit).all()
    
    return make_response(data=[{
        "id": r.id, "date": r.date, "state": r.state, "district": r.district,
        "market": r.market, "commodity": r.commodity, "variety": r.variety,
        "min_price": r.min_price, "max_price": r.max_price, "modal_price": r.modal_price,
        "price_per_kg": r.price_per_kg, "unit": r.unit
    } for r in rows])

@router.get("/trends")
def get_trends(
    commodity: str,
    market: str,
    days: int = 7,
    db: Session = Depends(get_db_session)
):
    rows = db.query(Rate.date, Rate.modal_price, Rate.price_per_kg)\
             .filter(Rate.commodity.ilike(f"%{commodity}%"), Rate.market.ilike(f"%{market}%"))\
             .order_by(Rate.date.desc()).limit(days).all()
             
    data = [{"date": r.date, "modal_price": r.modal_price, "price_per_kg": r.price_per_kg} for r in rows]
    data.sort(key=lambda x: x["date"])
    
    return make_response(data=data)
