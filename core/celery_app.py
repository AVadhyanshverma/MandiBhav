import os
from celery import Celery
from celery.schedules import crontab
from core.config import REDIS_URL

celery_app = Celery(
    "mandibhav_tasks",
    broker=REDIS_URL,
    backend=REDIS_URL,
    include=["api.routes.scrape"]
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="Asia/Kolkata",
    enable_utc=True,
    worker_hijack_root_logger=False,
)

# Setup automated rescraping schedule
celery_app.conf.beat_schedule = {
    "daily-full-scrape-night": {
        "task": "api.routes.scrape.run_full_scraper_job",
        # Schedule for 2:00 AM at night (or 2:00 PM if specifically referring to 14:00, but 02:00 AM fits "night")
        "schedule": crontab(hour=2, minute=0),
        "args": ("scheduled_daily_scrape",)
    }
}