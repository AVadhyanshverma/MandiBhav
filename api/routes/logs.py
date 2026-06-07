import logging
from typing import Optional
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from db.session import get_db_session
from core.db_models import RequestLog
from api.utils import make_response

logger = logging.getLogger(__name__)

router = APIRouter()

@router.get("/logs")
def get_logs(limit: int = 100, route: Optional[str] = None, db: Session = Depends(get_db_session)):
    query = db.query(RequestLog)
    
    if route:
        query = query.filter(RequestLog.route.ilike(f"%{route}%"))
        
    rows = query.order_by(RequestLog.timestamp.desc()).limit(limit).all()
    
    return make_response(data=[{
        "id": r.id, "timestamp": r.timestamp, "method": r.method, "route": r.route,
        "full_path": r.full_path, "ip": r.ip, "user_agent": r.user_agent,
        "status_code": r.status_code, "response_time_ms": r.response_time_ms,
        "created_at": r.created_at
    } for r in rows])
