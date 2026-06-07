# Architecture & Completion Strategy

## 1. Minimal Viable Production Architecture

```mermaid
graph TD
    subgraph "External"
        Users[WhatsApp Users]
        NVIDIA[NVIDIA NIM APIs]
        Agmarknet[Agmarknet.gov.in]
    end

    subgraph "Docker Compose / Production Environment"
        subgraph "Node Service Container"
            Baileys[Node.js WhatsApp Bridge :3000]
        end

        subgraph "Python API Container"
            FastAPI[FastAPI Server :8000]
        end

        subgraph "Python Worker Container"
            CeleryWorker[Celery Worker (Scraper)]
        end

        subgraph "Infrastructure Services"
            Redis[(Redis :6379)]
        end

        subgraph "Volumes"
            DB_Volume[(SQLite DBs with WAL)]
            Auth_Volume[(WhatsApp Auth State)]
        end
    end

    Users <--> Baileys
    Baileys <-->|HTTP POST| FastAPI
    FastAPI <--> NVIDIA
    FastAPI -->|Publish Task| Redis
    Redis -->|Consume Task| CeleryWorker
    CeleryWorker <--> Agmarknet
    
    FastAPI <--> DB_Volume
    CeleryWorker <--> DB_Volume
    Baileys <--> Auth_Volume
```

## 2. Technology Choices & Justifications

| Component | Choice | Justification |
|-----------|--------|---------------|
| **API Framework** | FastAPI | Already heavily utilized. Excellent for async AI calls and OpenAPI documentation. |
| **WhatsApp Bridge** | Node.js (Baileys) | Standard for unofficial WhatsApp integration. Needs to be decoupled from Python process. |
| **Database** | SQLite (WAL Mode) | Sufficient for small-to-medium loads if configured with Write-Ahead Logging. Simplifies deployment (no heavy DB container needed). Will upgrade to SQLAlchemy ORM for safety and migrations. |
| **Task Queue** | Celery + Redis | Required for long-running Playwright scraping tasks to prevent blocking the API. |
| **Containerization**| Docker Compose | Essential for reliable, multi-service deployment (API, Node, Worker, Redis). |

## 3. Database Schema (SQLAlchemy ORM)

Moving from raw SQL to SQLAlchemy to ensure safety, easier migrations (Alembic), and connection pooling.

**Models:**
- `User`: `id`, `phone` (unique), `commodity`, `market`, `state`, `language`, `is_active`, `subscribed_at`.
- `CommodityGroup`: `id`, `name`.
- `Commodity`: `id`, `group_name`, `commodity_name`, `last_checked_date`.
- `Rate`: `id`, `date`, `state`, `district`, `market`, `commodity`, `variety`, `min_price`, `max_price`, `modal_price`.
- *Loggers DB will be replaced by standard `logging` to stdout for better DevOps observability.*

## 4. API Design

The API will expose the following structured REST interfaces with Pydantic validation:
- **WhatsApp Webhook**: `POST /api/messages/process` (Takes `phone`, `text`).
- **User Management**: `POST /api/users/subscribe`, `DELETE /api/users/{phone}/unsubscribe`.
- **Commodity/Rates**: `GET /api/rates`, `GET /api/commodities`.
- **Scraping Triggers**: `POST /api/scrape` (Secured via API Key).

## 5. Security Model

- **Environment Secrets**: `NVIDIA_API_KEY`, `ADMIN_API_KEY` loaded via `pydantic-settings`.
- **API Security**: Internal APIs called by the AI/Admin (`/api/scrape`) will require `X-API-Key` matching `ADMIN_API_KEY`.
- **WhatsApp Auth**: Baileys `auth_info` stored in a persistent Docker volume to prevent constant QR code scanning.
- **Dependency Security**: Avoid logging sensitive API responses; mask phone numbers in application logs.

## 6. Completion Strategy (Phase 3 Execution)

1. **DevOps & Infra**:
   - Create `docker-compose.yml`.
   - Create `Dockerfile.python` (Multi-stage with Playwright).
   - Create `Dockerfile.node`.
   - Refactor `main.py` to stop spawning `server.js`.
2. **Database Upgrade**:
   - Implement `core/db_models.py` (SQLAlchemy).
   - Update `db/database.py` to use SQLAlchemy sessions.
   - Refactor `api/routes/*.py` to use ORM instead of raw `c.execute()`.
3. **Background Jobs**:
   - Create a Celery worker entry point.
   - Hook up `api/routes/scrape.py` to trigger Celery tasks.
4. **Code Quality**:
   - Implement `api/middleware.py` properly (remove SQLite logging, add standard JSON logging).
   - Add `.env.example`.

We will start executing Phase 3 by containerizing the application and decoupling the services.
