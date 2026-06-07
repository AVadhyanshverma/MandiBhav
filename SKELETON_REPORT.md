# MandiBhav - Codebase Skeleton Report

## 1. Current Architecture

```mermaid
graph TD
    subgraph "WhatsApp Network"
        Users[WhatsApp Users]
    end

    subgraph "Node.js Service (Bridge)"
        Baileys[Baileys Client]
        Express[Express API :3000]
    end

    subgraph "Python Backend (Core)"
        FastAPI[FastAPI App :8000]
        AI[NVIDIA NIM AI Client]
        Scraper[Playwright Scraper]
        Celery[Celery Task Queue]
    end

    subgraph "Data Storage"
        SQLite_Mandi[(mandibhav.db)]
        SQLite_Logs[(loggers.db)]
        Redis[(Redis - Broker)]
    end

    Users <-->|WhatsApp Protocol| Baileys
    Baileys <--> Express
    Express -->|POST /api/messages/process| FastAPI
    FastAPI <--> AI
    FastAPI <--> SQLite_Mandi
    FastAPI <--> SQLite_Logs
    FastAPI --> Celery
    Celery <--> Redis
    Celery --> Scraper
    Scraper -->|Internet| Agmarknet[Agmarknet.gov.in]
```

## 2. Completion Percentage per Module

| Module | Status | Completion % | Notes |
|--------|--------|--------------|-------|
| **Core API (FastAPI)** | Bone | 80% | Basic routes exist, but needs robust error handling and validation. |
| **WhatsApp Bridge** | Bone | 75% | Baileys is working, but process lifecycle is brittle (managed by Python). |
| **AI Integration** | Bone | 90% | Good prompt injection and API tooling mechanism. |
| **Database** | Stub | 40% | Uses raw SQLite queries. Lacks migrations, proper ORM, and connection pooling for concurrent access. |
| **Scraper** | Bone | 85% | Playwright works but can fail silently or cause memory leaks if not managed well. |
| **Background Jobs** | Stub | 20% | `celery_app.py` exists, but no worker entry point or process management. |
| **DevOps / Infra** | Missing | 0% | No Docker, CI/CD, proper environment configurations, or health monitoring setup. |
| **Testing** | Missing | 0% | No unit, integration, or E2E tests. |

## 3. Critical Gaps Ranked by Deployment Blocker Severity

### P0 - Critical Blockers for Production
1. **Process Management**: `main.py` spawning `node server.js` via `subprocess` is extremely unstable for production. They must run as separate containers/services.
2. **Database Migrations & ORM**: Using raw SQLite via `db/database.py` will cause locking issues under load. Needs migration management and possibly a shift to PostgreSQL or a robust SQLite setup with WAL mode and connection pooling.
3. **Background Workers**: Celery is configured but there is no mechanism to run workers and a Redis broker needs to be managed for production.

### P1 - High Priority for Reliability
4. **Dockerization**: The app is tightly coupled to the host system. Needs multi-stage `Dockerfile`s and `docker-compose.yml` for reproducible environments.
5. **Testing**: Zero test coverage. Needs critical path testing for AI flows, message bridging, and scraper reliability.
6. **Observability**: Logs are being written to a SQLite DB (`loggers.db`), which is an anti-pattern. Needs structured JSON logging to stdout.

### P2 - Medium Priority for Maintainability
7. **Secrets Management**: Better enforcement of `.env` configuration (e.g., using `pydantic-settings`).
8. **CI/CD Pipeline**: GitHub Actions for linting, testing, and deployment.

### P3 - Enhancements
9. **Rate Limiting**: WhatsApp API rate limits and API endpoint rate limits to prevent abuse.

---

## 4. Tech Stack Audit

- **Python Ecosystem**: FastAPI (0.100.0+), Uvicorn, Playwright, Celery, Redis, OpenAI SDK (NVIDIA client).
- **Node Ecosystem**: Express, @whiskeysockets/baileys (v7.0.0-rc11).
- **Storage**: SQLite (currently), Redis (for Celery).
- **Data Source**: Web scraping (Agmarknet).
- **AI**: NVIDIA NIM APIs.

## Next Steps
Proceeding to Phase 2: Architecture & Completion Strategy to resolve the P0 and P1 gaps.
