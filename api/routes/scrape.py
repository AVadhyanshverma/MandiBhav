from fastapi import APIRouter, Depends, HTTPException, Security, Request
from fastapi.security.api_key import APIKeyHeader
from pydantic import BaseModel
import os
import uuid
import time
import json
from datetime import datetime
import logging
import redis

from core.celery_app import celery_app
from api.utils import make_response
from scrapper.automations._price_finder import AgmarknetScraper
from scrapper.automations._list_creator import scrape_options
from db_arranger import migrate
from db.session import SessionLocal
from core.db_models import Commodity, CommodityGroup, Rate
from core.config import REDIS_URL, ADMIN_API_KEY
from api.rate_limiter import RateLimiter

router = APIRouter()
logger = logging.getLogger(__name__)

scrape_limiter = RateLimiter(requests_limit=5, window_seconds=3600)

# Redis setup for state/locking
redis_client = redis.Redis.from_url(REDIS_URL, decode_responses=True)
LOCK_KEY = "scrape_lock"
STATUS_KEY = "scrape_status"

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)

def verify_api_key(api_key: str = Security(api_key_header)):
    if api_key != ADMIN_API_KEY:
        raise HTTPException(status_code=403, detail="Could not validate credentials")
    return api_key

class ScrapeRequest(BaseModel):
    commodity_group: str = "Vegetables"
    commodity: str = "Potato"

def update_status(is_scraping=False, progress=None, current_job=None, last_scrape_time=None):
    status = get_current_status()
    if is_scraping is not None: status["is_scraping"] = is_scraping
    if progress is not None: status["progress"] = progress
    if current_job is not None: status["current_job"] = current_job
    if last_scrape_time is not None: status["last_scrape_time"] = last_scrape_time
    redis_client.set(STATUS_KEY, json.dumps(status))

def get_current_status():
    status = redis_client.get(STATUS_KEY)
    if status:
        return json.loads(status)
    return {"is_scraping": False, "last_scrape_time": None, "current_job": None, "progress": None}

@celery_app.task(bind=True)
def run_scraper_job(self, group: str, commodity: str, job_id: str):
    scraper = None
    try:
        update_status(is_scraping=True, current_job=job_id, progress=f"Scraping single commodity: {commodity} ({group})")
        logger.info(f"[{job_id}] Starting background scrape for {group} / {commodity}")
        
        scraper = AgmarknetScraper(headless=True, slow_mo=50)
        scraper.start()
        data = scraper.search(
            price_arrivals="Price",
            commodity_group=group,
            commodity=commodity,
        )
        
        if not data:
            logger.info(f"[{job_id}] No data found for {commodity}.")
            return
            
        temp_filename = f"temp_scrape_{job_id}.json"
        AgmarknetScraper.save_data(data, temp_filename)
        
        logger.info(f"[{job_id}] Migrating {len(data)} rows to DB...")
        migrate(temp_filename, dry_run=False, date_override=None, force_row_date=False)
        
        if os.path.exists(temp_filename):
            os.remove(temp_filename)
            
        update_status(last_scrape_time=datetime.now().isoformat())
        logger.info(f"[{job_id}] Scraping and migration completed successfully.")
        
    except Exception as e:
        logger.error(f"[{job_id}] Scraping error: {e}", exc_info=True)
    finally:
        if scraper:
            try:
                scraper.close()
            except Exception as se:
                logger.error(f"[{job_id}] Error closing scraper browser: {se}")
                
        today_str = datetime.now().strftime("%Y-%m-%d")
        db = SessionLocal()
        try:
            comm = db.query(Commodity).filter(Commodity.commodity_name == commodity).first()
            if comm:
                comm.last_checked_date = today_str
                db.commit()
        except Exception as db_e:
            db.rollback()
            logger.error(f"[{job_id}] Error updating last_checked_date: {db_e}")
        finally:
            db.close()
            
        redis_client.delete(LOCK_KEY)
        update_status(is_scraping=False, current_job=None, progress="Done")

@celery_app.task(bind=True)
def run_metadata_scraper_job(self, job_id: str):
    try:
        update_status(is_scraping=True, current_job=job_id, progress="Fetching complete commodity list (this takes a few minutes)...")
        options_data = scrape_options(headless=True)
        
        db = SessionLocal()
        try:
            groups = options_data.get("commodity_groups", [])
            commodities_dict = options_data.get("commodities", {})
            
            for group_name in groups:
                if not db.query(CommodityGroup).filter(CommodityGroup.name == group_name).first():
                    db.add(CommodityGroup(name=group_name))
                
            total_commodities = 0
            for group_name, comms in commodities_dict.items():
                for comm_name in comms:
                    if not db.query(Commodity).filter(Commodity.group_name == group_name, Commodity.commodity_name == comm_name).first():
                        db.add(Commodity(group_name=group_name, commodity_name=comm_name))
                        total_commodities += 1
                    
            db.commit()
        except Exception as e:
            db.rollback()
            raise e
        finally:
            db.close()
            
        update_status(last_scrape_time=datetime.now().isoformat())
        logger.info(f"[{job_id}] Extracted {total_commodities} commodities across {len(groups)} groups.")
        logger.info(f"[{job_id}] Metadata scrape completed successfully.")
        
    except Exception as e:
        logger.error(f"[{job_id}] Metadata Scraping error: {e}", exc_info=True)
    finally:
        redis_client.delete(LOCK_KEY)
        update_status(is_scraping=False, current_job=None, progress="Done")

@celery_app.task(bind=True)
def run_full_scraper_job(self, job_id: str):
    scraper = None
    try:
        update_status(is_scraping=True, current_job=job_id)
        
        today_str = datetime.now().strftime("%Y-%m-%d")
        update_status(progress=f"Clearing old data for {today_str}...")
        
        db = SessionLocal()
        all_pairs = []
        total_commodities = 0
        try:
            db.query(Rate).filter(Rate.date == today_str).delete()
            db.commit()
            
            update_status(progress="Fetching complete commodity list...")
            options_data = scrape_options(headless=True)
            
            groups = options_data.get("commodity_groups", [])
            commodities_dict = options_data.get("commodities", {})
            
            for group_name in groups:
                if not db.query(CommodityGroup).filter(CommodityGroup.name == group_name).first():
                    db.add(CommodityGroup(name=group_name))
                
            for group_name, comms in commodities_dict.items():
                for comm_name in comms:
                    if not db.query(Commodity).filter(Commodity.group_name == group_name, Commodity.commodity_name == comm_name).first():
                        db.add(Commodity(group_name=group_name, commodity_name=comm_name))
                    all_pairs.append((group_name, comm_name))
                    total_commodities += 1
                    
            db.commit()
        except Exception as e:
            db.rollback()
            raise e
        finally:
            db.close()
            
        logger.info(f"[{job_id}] Extracted {total_commodities} commodities. Starting deep scrape...")
        
        scraper = AgmarknetScraper(headless=True, slow_mo=50)
        scraper.start()
        
        for idx, (group, comm) in enumerate(all_pairs, 1):
            update_status(progress=f"Scraping {idx} of {total_commodities}: {comm} ({group})")
            logger.info(f"[{job_id}] Progress: {idx}/{total_commodities} - {comm}")
            
            try:
                data = scraper.search(
                    price_arrivals="Price",
                    commodity_group=group,
                    commodity=comm,
                )
                
                if data:
                    temp_filename = f"temp_scrape_{job_id}.json"
                    AgmarknetScraper.save_data(data, temp_filename)
                    migrate(temp_filename, dry_run=False, date_override=None, force_row_date=False)
                    if os.path.exists(temp_filename):
                        os.remove(temp_filename)
            except Exception as e:
                logger.error(f"[{job_id}] Failed to scrape {comm}: {e}", exc_info=True)
                
            time.sleep(5)
            
            if idx % 50 == 0 and idx < total_commodities:
                update_status(progress=f"Restarting browser (memory flush) at {idx}/{total_commodities}...")
                try:
                    scraper.close()
                except:
                    pass
                time.sleep(10)
                scraper = AgmarknetScraper(headless=True, slow_mo=50)
                scraper.start()
                
        update_status(last_scrape_time=datetime.now().isoformat())
        logger.info(f"[{job_id}] Full scrape completed successfully.")
        
    except Exception as e:
        logger.error(f"[{job_id}] Full Scraping error: {e}", exc_info=True)
    finally:
        if scraper:
            try:
                scraper.close()
            except:
                pass
        redis_client.delete(LOCK_KEY)
        update_status(is_scraping=False, current_job=None, progress="Done")


@router.post("/scrape")
async def trigger_scrape(request: ScrapeRequest, request_obj: Request, api_key: str = Depends(verify_api_key)):
    await scrape_limiter.check(request_obj)
    if not redis_client.set(LOCK_KEY, "locked", nx=True, ex=3600): # 1 hour lock max
        return make_response(error="A live data fetch is already running. Please wait for it to complete.")
        
    job_id = f"single_{uuid.uuid4().hex[:6]}"
    run_scraper_job.delay(request.commodity_group, request.commodity, job_id)
    
    return make_response(data={"message": f"Live data search initiated for {request.commodity}!", "job_id": job_id})

@router.post("/scrape/full")
def trigger_full_scrape(api_key: str = Depends(verify_api_key)):
    if not redis_client.set(LOCK_KEY, "locked", nx=True, ex=86400): # 24 hour lock max for full scrape
        return make_response(error="A live data fetch is already running. Please wait for it to complete.")
        
    job_id = f"full_{uuid.uuid4().hex[:6]}"
    run_full_scraper_job.delay(job_id)
    
    return make_response(data={"message": "Full database refresh initiated!", "job_id": job_id})

@router.post("/scrape/metadata")
def trigger_metadata_scrape(api_key: str = Depends(verify_api_key)):
    if not redis_client.set(LOCK_KEY, "locked", nx=True, ex=3600):
        return make_response(error="A live data fetch is already running. Please wait for it to complete.")
        
    job_id = f"meta_{uuid.uuid4().hex[:6]}"
    run_metadata_scraper_job.delay(job_id)
    
    return make_response(data={"message": "Market metadata refresh initiated!", "job_id": job_id})

@router.get("/scrape/status")
def get_scrape_status():
    return make_response(data=get_current_status())