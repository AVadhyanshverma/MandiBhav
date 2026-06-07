import logging
from fastapi import APIRouter, Depends, HTTPException, Security
from fastapi.security.api_key import APIKeyHeader
from sqlalchemy.orm import Session
from db.session import get_db_session
from core.db_models import User, Rate, Commodity, CommodityGroup, RequestLog, Message
from core.config import ADMIN_API_KEY
from api.utils import make_response

logger = logging.getLogger(__name__)

router = APIRouter()
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)

def verify_api_key(api_key: str = Security(api_key_header)):
    if api_key != ADMIN_API_KEY:
        raise HTTPException(status_code=403, detail="Could not validate credentials")
    return api_key

@router.get("/users")
def get_all_users(api_key: str = Depends(verify_api_key), db: Session = Depends(get_db_session)):
    """List all registered users."""
    users = db.query(User).all()
    return make_response(data=[{
        "id": u.id,
        "phone": u.phone,
        "country": u.country,
        "language": u.language,
        "commodity": u.commodity,
        "market": u.market,
        "state": u.state,
        "is_active": u.is_active,
        "subscribed_at": u.subscribed_at.isoformat() if u.subscribed_at else None
    } for u in users])

@router.delete("/users/{phone}")
def delete_user(phone: str, api_key: str = Depends(verify_api_key), db: Session = Depends(get_db_session)):
    """Delete a specific user and their conversation history."""
    user = db.query(User).filter(User.phone == phone).first()
    if not user:
        return make_response(error="User not found")
        
    db.delete(user)
    db.query(Message).filter(Message.phone == phone).delete()
    db.commit()
    return make_response(data={"message": f"User {phone} and their history deleted."})

@router.delete("/db/clean")
def clean_database(api_key: str = Depends(verify_api_key), db: Session = Depends(get_db_session)):
    """Clean the whole database at once."""
    try:
        db.query(Rate).delete()
        db.query(Commodity).delete()
        db.query(CommodityGroup).delete()
        db.query(Message).delete()
        db.query(RequestLog).delete()
        db.query(User).delete()
        db.commit()
        return make_response(data={"message": "Entire database has been completely wiped clean."})
    except Exception as e:
        db.rollback()
        logger.error(f"Error cleaning DB: {e}")
        return make_response(error=f"Failed to clean DB: {str(e)}")
