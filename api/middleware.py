import time
import json
import logging
from datetime import datetime
from fastapi import Request

# Setup standard JSON logger
logger = logging.getLogger("api.requests")
logger.setLevel(logging.INFO)

# To ensure it goes to stdout if not configured
if not logger.handlers:
    import sys
    handler = logging.StreamHandler(sys.stdout)
    formatter = logging.Formatter('%(message)s')
    handler.setFormatter(formatter)
    logger.addHandler(handler)

from db.session import SessionLocal
from core.db_models import RequestLog

async def log_requests(request: Request, call_next):
    start_time = time.time()
    
    response = await call_next(request)
    
    process_time = (time.time() - start_time) * 1000
    
    timestamp = datetime.now().isoformat()
    method = request.method
    route = request.url.path
    full_path = str(request.url)
    ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")
    status_code = response.status_code
    response_time_ms = round(process_time, 2)

    log_data = {
        "timestamp": timestamp,
        "method": method,
        "route": route,
        "full_path": full_path,
        "ip": ip,
        "user_agent": user_agent,
        "status_code": status_code,
        "response_time_ms": response_time_ms
    }
    
    logger.info(json.dumps(log_data))

    # Async write to DB via SQLAlchemy
    try:
        db = SessionLocal()
        new_log = RequestLog(
            timestamp=timestamp,
            method=method,
            route=route,
            full_path=full_path,
            ip=ip,
            user_agent=user_agent,
            status_code=status_code,
            response_time_ms=response_time_ms
        )
        db.add(new_log)
        db.commit()
    except Exception as e:
        logger.error(f"Failed to write request log to DB: {e}")
    finally:
        db.close()
        
    return response
