import logging
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import func
from db.session import get_db_session
from core.db_models import Rate
from api.utils import make_response

logger = logging.getLogger(__name__)

router = APIRouter()

@router.get("/")
def health_check(db: Session = Depends(get_db_session)):
    stats = {}
    try:
        stats["total_rows"] = db.query(func.count(Rate.id)).scalar()
        stats["commodities"] = db.query(func.count(func.distinct(Rate.commodity))).scalar()
        stats["markets"] = db.query(func.count(func.distinct(Rate.market))).scalar()
        stats["states"] = db.query(func.count(func.distinct(Rate.state))).scalar()
    except Exception as e:
        logger.error(f"Health check error: {e}")
        stats["error"] = str(e)
        
    return make_response(data={"status": "healthy", "db_stats": stats}, count=1)
