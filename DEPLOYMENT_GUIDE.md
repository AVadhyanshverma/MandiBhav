# MandiBhav - Production Deployment Guide

This guide will walk you through deploying the MandiBhav WhatsApp bot using Docker Compose. The architecture is fully containerized, separating the Python FastAPI backend, the Node.js Baileys bridge, Redis, and a Celery worker for background scraping tasks.

## Prerequisites

1. **VPS/Server**: Ubuntu 22.04 LTS (Recommended: 2 vCPUs, 4GB RAM).
2. **Docker & Docker Compose**: Installed on the server.
3. **API Keys**:
   - `NVIDIA_API_KEY`: Get this from NVIDIA NIM.
   - `ADMIN_API_KEY`: Generate a secure random string for internal webhook access.

## Step 1: Clone and Configure

1. SSH into your production server:
   ```bash
   ssh user@your-server-ip
   ```

2. Clone the repository:
   ```bash
   git clone https://github.com/your-org/MandiBhav.git
   cd MandiBhav
   ```

3. Setup environment variables:
   ```bash
   cp .env.example .env
   nano .env
   ```
   *Fill in your `NVIDIA_API_KEY` and set a strong `ADMIN_API_KEY`.*

## Step 2: Build and Start Containers

We use `docker-compose` to orchestrate all services.

1. Build the images (this takes a few minutes as it installs Playwright browsers):
   ```bash
   docker-compose build
   ```

2. Start the services in detached mode:
   ```bash
   docker-compose up -d
   ```

3. Verify all containers are running:
   ```bash
   docker-compose ps
   ```
   *You should see `api`, `whatsapp-bridge`, `worker`, and `redis` in an `Up` state.*

## Step 3: Authenticate WhatsApp

The Node.js bridge needs to be linked to a WhatsApp account.

1. View the logs for the WhatsApp bridge:
   ```bash
   docker-compose logs -f whatsapp-bridge
   ```

2. You will see a QR code rendered in the terminal.
3. Open WhatsApp on the phone you want to use as the bot.
4. Go to **Linked Devices** -> **Link a Device**.
5. Scan the QR code on your terminal screen.
6. Once connected, press `Ctrl+C` to exit the logs.

*Note: The authentication state is saved in the `auth_info_data` Docker volume. You will not need to scan the QR code again if the container restarts.*

## Step 4: Verify Database and App Health

1. Check the API health endpoint:
   ```bash
   curl http://localhost:8000/
   ```
   *Expected output: `{"status": "ok", ...}`*

2. Trigger an initial test scrape to populate the SQLite database:
   ```bash
   curl -X POST http://localhost:8000/api/scrape \
        -H "X-API-Key: YOUR_ADMIN_API_KEY" \
        -H "Content-Type: application/json" \
        -d '{"commodity_group": "Vegetables", "commodity": "Potato"}'
   ```
   *Check the worker logs (`docker-compose logs -f worker`) to see the Playwright scraper in action.*

## Step 5: Setting up Nginx (Reverse Proxy & SSL) - Optional but Recommended

If you want to expose the API externally (e.g., for webhooks or a dashboard):

1. Install Nginx and Certbot:
   ```bash
   sudo apt install nginx certbot python3-certbot-nginx
   ```

2. Create an Nginx config `/etc/nginx/sites-available/mandibhav`:
   ```nginx
   server {
       server_name api.yourdomain.com;

       location / {
           proxy_pass http://localhost:8000;
           proxy_set_header Host $host;
           proxy_set_header X-Real-IP $remote_addr;
           proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
       }
   }
   ```

3. Enable the site and request an SSL certificate:
   ```bash
   sudo ln -s /etc/nginx/sites-available/mandibhav /etc/nginx/sites-enabled/
   sudo nginx -t
   sudo systemctl reload nginx
   sudo certbot --nginx -d api.yourdomain.com
   ```

## Troubleshooting Runbook

- **WhatsApp Bot not replying**: 
  - Check Node logs: `docker-compose logs --tail=50 whatsapp-bridge`.
  - If disconnected, restart the container: `docker-compose restart whatsapp-bridge`.
- **Prices not updating**: 
  - Check Celery worker logs: `docker-compose logs --tail=50 worker`.
  - Ensure the Agmarknet website is reachable from your server's IP.
- **Database Locked Errors**: 
  - We use SQLite in WAL mode with SQLAlchemy. However, if extreme concurrent load causes locks, consider migrating to PostgreSQL by updating `SQLALCHEMY_DATABASE_URL` in `core/config.py` and adding a `db` service to `docker-compose.yml`.

---
*Deployed successfully? Send a "Hi" to the bot's number to test!*
