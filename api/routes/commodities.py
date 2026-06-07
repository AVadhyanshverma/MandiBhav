from typing import Optional
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import func
from datetime import datetime
import uuid
import logging
from db.session import get_db_session
from core.db_models import Commodity, CommodityGroup, Rate
from api.utils import make_response
from api.routes.scrape import run_scraper_job, run_metadata_scraper_job, get_current_status

router = APIRouter()
logger = logging.getLogger(__name__)

@router.get("")
def get_commodities(db: Session = Depends(get_db_session)):
    """Fetch from the commodity group and list table made by the scraper."""
    rows = db.query(Commodity.group_name, Commodity.commodity_name).order_by(Commodity.group_name, Commodity.commodity_name).all()
    
    if len(rows) == 0:
        status = get_current_status()
        if not status.get("is_scraping"):
            job_id = f"meta_{uuid.uuid4().hex[:6]}"
            run_metadata_scraper_job.delay(job_id)
            logger.info("Auto-triggering background metadata scrape as commodities table is empty")
    
    return make_response(data=[{"group_name": r.group_name, "commodity_name": r.commodity_name} for r in rows])

@router.get("/search")
def search_commodities(q: str, limit: int = 10, db: Session = Depends(get_db_session)):
    if len(q) < 2:
        return make_response(error="Search query 'q' must be at least 2 characters long.")
    
    rows = db.query(Commodity.group_name, Commodity.commodity_name)\
             .filter(Commodity.commodity_name.ilike(f"%{q}%"))\
             .order_by(Commodity.commodity_name)\
             .limit(limit).all()
             
    return make_response(data=[{"group_name": r.group_name, "commodity_name": r.commodity_name} for r in rows])

@router.get("/{commodity}")
def get_commodity_profile(commodity: str, db: Session = Depends(get_db_session)):
    stats = db.query(
        func.count(func.distinct(Rate.market)).label('total_markets'),
        func.count(func.distinct(Rate.state)).label('total_states'),
        func.max(Rate.date).label('last_updated'),
        func.min(Rate.date).label('first_recorded')
    ).filter(Rate.commodity.ilike(commodity)).first()
    
    group_row = db.query(Commodity.group_name).filter(Commodity.commodity_name.ilike(commodity)).first()
    
    data = {
        "total_markets": stats.total_markets if stats and stats.total_markets else 0,
        "total_states": stats.total_states if stats and stats.total_states else 0,
        "last_updated": stats.last_updated if stats else None,
        "first_recorded": stats.first_recorded if stats else None,
        "commodity_name": commodity,
        "group_name": group_row.group_name if group_row else "Unknown"
    }
    
    return make_response(data=data)

@router.get("/{commodity}/prices")
def get_commodity_prices(
    commodity: str, 
    state: Optional[str] = None, 
    market: Optional[str] = None, 
    date: Optional[str] = None, 
    sort: str = "date_desc", 
    limit: int = 100, 
    offset: int = 0,
    db: Session = Depends(get_db_session)
):
    today_str = datetime.now().strftime("%Y-%m-%d")
    
    # Auto-trigger logic
    has_today_data = db.query(Rate).filter(Rate.commodity.ilike(commodity), Rate.date == today_str).first()
    
    if not has_today_data:
        status = get_current_status()
        if not status.get("is_scraping"):
            group_row = db.query(Commodity).filter(Commodity.commodity_name.ilike(commodity)).first()
            if group_row and group_row.last_checked_date != today_str:
                job_id = f"auto_{uuid.uuid4().hex[:6]}"
                run_scraper_job.delay(group_row.group_name, group_row.commodity_name, job_id)
                logger.info(f"Auto-triggering background scrape for {group_row.commodity_name}")

    query = db.query(Rate).filter(Rate.commodity.ilike(commodity))
    
    if state:
        query = query.filter(Rate.state.ilike(f"%{state}%"))
    if market:
        query = query.filter(Rate.market.ilike(f"%{market}%"))
    if date:
        query = query.filter(Rate.date == date)
        
    if sort == "date_desc":
        query = query.order_by(Rate.date.desc())
    elif sort == "date_asc":
        query = query.order_by(Rate.date.asc())
    elif sort == "price_desc":
        query = query.order_by(Rate.modal_price.desc())
    elif sort == "price_asc":
        query = query.order_by(Rate.modal_price.asc())
    else:
        query = query.order_by(Rate.date.desc())
        
    rows = query.limit(limit).offset(offset).all()
    
    return make_response(data=[{
        "id": r.id, "date": r.date, "state": r.state, "district": r.district,
        "market": r.market, "commodity": r.commodity, "variety": r.variety,
        "min_price": r.min_price, "max_price": r.max_price, "modal_price": r.modal_price,
        "price_per_kg": r.price_per_kg, "unit": r.unit
    } for r in rows])

@router.get("/{commodity}/history")
def get_commodity_history(
    commodity: str, 
    market: Optional[str] = None, 
    state: Optional[str] = None, 
    days: int = 7, 
    aggregate: str = "daily",
    db: Session = Depends(get_db_session)
):
    query = db.query(
        Rate.date,
        func.avg(Rate.modal_price).label('avg_price'),
        func.min(Rate.min_price).label('min_price'),
        func.max(Rate.max_price).label('max_price')
    ).filter(Rate.commodity.ilike(commodity))
    
    if market:
        query = query.filter(Rate.market.ilike(f"%{market}%"))
    if state:
        query = query.filter(Rate.state.ilike(f"%{state}%"))
        
    rows = query.group_by(Rate.date).order_by(Rate.date.desc()).limit(days).all()
    
    data = [{"date": r.date, "avg_price": round(r.avg_price, 2) if r.avg_price else 0.0, "min_price": r.min_price, "max_price": r.max_price} for r in rows]
    data.sort(key=lambda x: x["date"])
    
    return make_response(data=data)

@router.get("/{commodity}/markets")
def get_commodity_markets(commodity: str, db: Session = Depends(get_db_session)):
    rows = db.query(Rate.market, Rate.state).filter(Rate.commodity.ilike(commodity)).distinct().order_by(Rate.market).all()
    return make_response(data=[{"market": r.market, "state": r.state} for r in rows])

@router.get("/{commodity}/states")
def get_commodity_states(commodity: str, db: Session = Depends(get_db_session)):
    rows = db.query(Rate.state).filter(Rate.commodity.ilike(commodity)).distinct().order_by(Rate.state).all()
    return make_response(data=[r.state for r in rows])
