import logging
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from typing import Optional
from sqlalchemy.orm import Session
from db.session import get_db_session
from core.db_models import User
from api.utils import make_response

logger = logging.getLogger(__name__)

router = APIRouter()

class SubscribeRequest(BaseModel):
    phone: str
    commodity: str
    market: Optional[str] = None
    state: Optional[str] = None
    language: str = 'hi'

@router.post("/subscribe")
def subscribe_user(request: SubscribeRequest, db: Session = Depends(get_db_session)):
    try:
        user = db.query(User).filter(User.phone == request.phone).first()
        
        if user:
            existing_commodities = user.commodity.split(",") if user.commodity else []
            existing_commodities = [comm.strip() for comm in existing_commodities if comm.strip()]
            
            if request.commodity not in existing_commodities:
                existing_commodities.append(request.commodity)
            
            user.commodity = ",".join(existing_commodities)
            if request.market: user.market = request.market
            if request.state: user.state = request.state
            if request.language: user.language = request.language
            user.is_active = True
        else:
            user = User(
                phone=request.phone,
                commodity=request.commodity,
                market=request.market,
                state=request.state,
                language=request.language,
                is_active=True
            )
            db.add(user)
            
        db.commit()
        return make_response(data={"message": f"Successfully subscribed {request.phone} to {request.commodity}!"})
    except Exception as e:
        db.rollback()
        logger.error(f"Error subscribing user: {e}")
        return make_response(error="Failed to subscribe user")

@router.get("/{phone}")
def get_user(phone: str, db: Session = Depends(get_db_session)):
    user = db.query(User).filter(User.phone == phone).first()
    if not user:
        return make_response(error="User not found")
        
    return make_response(data={
        "phone": user.phone,
        "commodity": user.commodity,
        "market": user.market,
        "state": user.state,
        "language": user.language,
        "is_active": user.is_active
    })

@router.delete("/{phone}/unsubscribe")
def unsubscribe_user(phone: str, commodity: Optional[str] = None, db: Session = Depends(get_db_session)):
    try:
        user = db.query(User).filter(User.phone == phone).first()
        if not user:
            return make_response(error="User not found")
            
        if commodity:
            existing_commodities = user.commodity.split(",") if user.commodity else []
            existing_commodities = [comm.strip() for comm in existing_commodities if comm.strip()]
            
            if commodity in existing_commodities:
                existing_commodities.remove(commodity)
                
            user.commodity = ",".join(existing_commodities)
            
            if len(existing_commodities) == 0:
                user.is_active = False
                msg = f"Unsubscribed {phone} from {commodity}. No commodities left, account inactive."
            else:
                msg = f"Unsubscribed {phone} from {commodity}."
        else:
            user.is_active = False
            msg = f"Fully unsubscribed {phone}."
            
        db.commit()
        return make_response(data={"message": msg})
    except Exception as e:
        db.rollback()
        logger.error(f"Error unsubscribing user: {e}")
        return make_response(error="Failed to unsubscribe user")
