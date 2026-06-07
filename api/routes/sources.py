from fastapi import APIRouter, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
import logging
import uuid
import json
import redis
from core.config import REDIS_URL
from api.utils import make_response

logger = logging.getLogger(__name__)

router = APIRouter()
redis_client = redis.Redis.from_url(REDIS_URL, decode_responses=True)

class SourceItem(BaseModel):
    url: str
    title: str

class SourceRequest(BaseModel):
    sources: list[SourceItem]

@router.post("")
def generate_sources_link(req: SourceRequest):
    """Stores the web search sources in Redis for 1 minute and returns a temporary link."""
    try:
        source_id = str(uuid.uuid4())
        data = [{"url": s.url, "title": s.title} for s in req.sources]
        
        # Store for 60 seconds (1 minute)
        redis_client.setex(f"sources:{source_id}", 60, json.dumps(data))
        
        # Assuming the app runs on localhost:8000 for this example, or behind a reverse proxy
        # The AI will format it based on its base_url configuration
        return make_response(data={"path": f"/api/sources/{source_id}"})
    except Exception as e:
        logger.error(f"Failed to generate sources link: {e}")
        return make_response(error="Failed to generate sources link.")

@router.get("/{source_id}", response_class=HTMLResponse)
def render_sources_page(source_id: str):
    """Renders a minimal HTML page with the sources. Expires after 1 minute."""
    data_str = redis_client.get(f"sources:{source_id}")
    
    if not data_str:
        return HTMLResponse(
            content="""
            <html>
                <head>
                    <meta name="viewport" content="width=device-width, initial-scale=1">
                    <title>Link Expired</title>
                    <style>
                        body { font-family: system-ui, sans-serif; text-align: center; padding: 40px; background: #f9fafb; color: #333; }
                        h2 { color: #dc2626; }
                    </style>
                </head>
                <body>
                    <h2>Link Expired</h2>
                    <p>For your privacy and security, source links automatically expire after 1 minute.</p>
                </body>
            </html>
            """,
            status_code=404
        )
        
    try:
        sources = json.loads(data_str)
    except Exception:
        sources = []
        
    list_html = ""
    for idx, s in enumerate(sources, 1):
        list_html += f"""
        <div class="card">
            <h3>{idx}. {s.get('title', 'Unknown Source')}</h3>
            <a href="{s.get('url', '#')}" target="_blank" rel="noopener noreferrer">Visit Website ↗</a>
        </div>
        """
        
    html_content = f"""
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>MandiBhav - Web Search Sources</title>
        <style>
            body {{
                font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
                background-color: #f3f4f6;
                color: #1f2937;
                line-height: 1.5;
                padding: 20px;
                max-width: 600px;
                margin: 0 auto;
            }}
            .header {{
                text-align: center;
                margin-bottom: 30px;
            }}
            .header h1 {{
                color: #16a34a;
                margin-bottom: 5px;
            }}
            .header p {{
                color: #6b7280;
                font-size: 0.9rem;
            }}
            .card {{
                background: white;
                border-radius: 8px;
                padding: 16px;
                margin-bottom: 16px;
                box-shadow: 0 1px 3px rgba(0,0,0,0.1);
            }}
            .card h3 {{
                margin: 0 0 8px 0;
                font-size: 1.1rem;
            }}
            .card a {{
                display: inline-block;
                color: #2563eb;
                text-decoration: none;
                font-weight: 500;
                font-size: 0.95rem;
            }}
            .card a:hover {{
                text-decoration: underline;
            }}
            .footer {{
                text-align: center;
                margin-top: 40px;
                font-size: 0.8rem;
                color: #9ca3af;
            }}
        </style>
    </head>
    <body>
        <div class="header">
            <h1>MandiBhav Sources</h1>
            <p>Here are the web sources used to answer your query. This link will expire shortly.</p>
        </div>
        
        {list_html}
        
        <div class="footer">
            <p>Powered by MandiBhav AI & DuckDuckGo</p>
        </div>
    </body>
    </html>
    """
    
    return HTMLResponse(content=html_content)
