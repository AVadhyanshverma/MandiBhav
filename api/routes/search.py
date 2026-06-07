from fastapi import APIRouter, HTTPException
import logging
from api.utils import make_response
from ddgs import DDGS
import httpx
from bs4 import BeautifulSoup
import asyncio
from pydantic import BaseModel

logger = logging.getLogger(__name__)

router = APIRouter()

class ScrapeRequest(BaseModel):
    urls: list[str]

@router.get("/search")
def search_duckduckgo(q: str, country: str = "India"):
    """Search the web for general agricultural information. Returns up to 30 results."""
    try:
        results = []
        with DDGS() as ddgs:
            # Append country for contextualized search
            query = f"{q} {country}"
            for r in ddgs.text(query, max_results=30):
                results.append({
                    "title": r.get("title"),
                    "url": r.get("href"),
                    "snippet": r.get("body")
                })
        return make_response(data=results)
    except Exception as e:
        logger.error(f"Search failed: {e}")
        return make_response(error="Search service is currently unavailable.")

@router.post("/webscrape")
async def webscrape_urls(req: ScrapeRequest):
    """Scrape the text content of up to 5 URLs concurrently with a strict timeout."""
    urls = req.urls[:5] # Enforce limit of 5 URLs max
    results = {}
    
    async def fetch_and_parse(url: str):
        if not url.startswith("http"):
            url = "http://" + url
            
        try:
            # Strict 5-second timeout
            async with httpx.AsyncClient(timeout=5.0, follow_redirects=True) as client:
                response = await client.get(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"})
                response.raise_for_status()
                
                soup = BeautifulSoup(response.text, 'html.parser')
                
                # Strip out irrelevant tags
                for element in soup(["script", "style", "meta", "noscript", "header", "footer", "nav", "aside"]):
                    element.decompose()
                    
                text = soup.get_text(separator=' ')
                
                # Clean whitespace
                lines = (line.strip() for line in text.splitlines())
                chunks = (phrase.strip() for line in lines for phrase in line.split("  "))
                text = '\n'.join(chunk for chunk in chunks if chunk)
                
                # Limit length per URL to prevent overwhelming context
                max_chars = 3000
                if len(text) > max_chars:
                    text = text[:max_chars] + "\n...[TRUNCATED]"
                    
                return url, text
        except Exception as e:
            return url, f"Failed to load page: {str(e)}"
            
    tasks = [fetch_and_parse(u) for u in urls]
    scraped_data = await asyncio.gather(*tasks)
    
    for url, text in scraped_data:
        results[url] = text
        
    return make_response(data=results)
