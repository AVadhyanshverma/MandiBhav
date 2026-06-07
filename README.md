# 🌾 MandiBhav — WhatsApp Mandi Price Bot

**Real-time Indian mandi prices on WhatsApp. No app download. No broker. Free forever.**

MandiBhav is an AI-powered WhatsApp bot that provides Indian farmers with live commodity prices from government mandis (via [Agmarknet](https://agmarknet.gov.in)). Farmers can check prices, subscribe to daily alerts, and get market trends — all in their preferred language.

---

## Architecture Overview

```
┌─────────────────────┐     HTTP      ┌──────────────────────┐     NVIDIA API
│   WhatsApp Users    │◄────────────► │   Node.js Bridge     │         │
│   (10 languages)    │   (Baileys)   │   server.js :3000    │         │
└─────────────────────┘               └──────────┬───────────┘         │
                                                 │ POST /api/messages  │
                                                 ▼                     │
                                      ┌──────────────────────┐         │
                                      │   FastAPI Backend    │◄────────┘
                                      │   main.py :8000      │
                                      │                      │
                                      │  ┌────────────────┐  │
                                      │  │  AI Client     │  │  (NVIDIA NIM)
                                      │  │  + Prompt Eng. │  │
                                      │  └────────────────┘  │
                                      │  ┌────────────────┐  │
                                      │  │  SQLite DBs    │  │
                                      │  │  mandibhav.db  │  │
                                      │  │  loggers.db    │  │
                                      │  └────────────────┘  │
                                      │  ┌────────────────┐  │
                                      │  │  Scrapers      │  │  (Playwright)
                                      │  │  Agmarknet.gov │  │
                                      │  └────────────────┘  │
                                      └──────────────────────┘
```

---

## Project Structure

```
MandiBhav/
├── main.py                    # FastAPI app entry point + Node.js lifecycle
├── server.js                  # WhatsApp bridge (Baileys v7)
├── package.json               # Node.js dependencies
├── requirements.txt           # Python dependencies
│
├── prompts.json               # 🧠 AI prompt engineering config (editable!)
├── templates.json             # 📝 Static message templates (welcome, language)
├── .env                       # 🔐 API keys (NVIDIA_API_KEY)
│
├── core/                      # Core business logic
│   ├── config.py              # App configuration (DB paths, host, port)
│   ├── ai_client.py           # NVIDIA NIM API wrapper (OpenAI-compatible)
│   ├── prompt_builder.py      # Loads prompts.json → builds system prompts
│   └── models/
│       └── _wrapper.py        # Pydantic models for AI requests/responses
│
├── api/                       # FastAPI routes & middleware
│   ├── utils.py               # Response helper (make_response)
│   ├── middleware.py           # HTTP request logging middleware
│   └── routes/
│       ├── messages.py        # 💬 WhatsApp message processing + AI
│       ├── commodities.py     # Commodity CRUD + auto-scrape trigger
│       ├── rates.py           # Price/rate queries
│       ├── users.py           # User subscription management
│       ├── scrape.py          # Scraping job management (background tasks)
│       ├── health.py          # Health check endpoint
│       ├── meta.py            # Markets & states lookup
│       └── logs.py            # Request log viewer
│
├── db/                        # Database layer
│   └── database.py            # SQLite connection + table init
│
├── db_arranger.py             # JSON → SQLite migration tool (CLI + importable)
│
└── scrapper/                  # Web scraping modules
    └── automations/
        ├── _price_finder.py   # Scrapes daily prices from Agmarknet
        └── _list_creator.py   # Scrapes commodity/group lists from Agmarknet
```

---

## How It Works

### Message Flow

1. **User sends WhatsApp message** → Baileys (Node.js) receives it
2. **Node.js forwards** to `POST /api/messages/process` on the Python backend
3. **Python processes** the message:
   - **New user** → Shows language selection (10 Indian languages)
   - **Language pending** → Saves language choice, shows welcome
   - **Active user** → Sends to AI with system prompt from `prompts.json`
4. **AI responds** → May include `(call /api/...)` to fetch live data
5. **Tool calling** → Python executes the API call, feeds result back to AI
6. **AI summarizes** → Natural language response in user's language
7. **Node.js sends** the reply back to WhatsApp

### AI Tool Calling

The AI can call internal APIs by outputting special patterns:

```
(call /api/commodities/Mango/prices)              → GET request
(call POST /api/users/subscribe {"phone":"..."})   → POST request
```

The backend detects these patterns, executes the API call, and feeds the result back to the AI for a natural-language summary.

---

## Configuration

### prompts.json — Prompt Engineering

This is the **single source of truth** for all AI behavior. Edit this file to change how the bot responds — **no code changes needed, no restart needed** (hot-reloaded on every message).

| Key | Purpose |
|-----|---------|
| `system_prompt.identity` | Who the AI is |
| `system_prompt.purpose` | What it does |
| `system_prompt.guidelines` | Behavioral rules (array of strings) |
| `system_prompt.api_routes` | API routes the AI can call |
| `model_config.model` | AI model name on NVIDIA NIM |
| `model_config.temperature` | Creativity (0.0 = deterministic, 1.0 = creative) |
| `model_config.max_tokens` | Max response length |

### templates.json — Static Messages

Contains the welcome message and language selection prompt. These are shown before the AI is involved (onboarding flow).

### .env — Secrets

```env
NVIDIA_API_KEY=nvapi-your-key-here
```

---

## API Reference

### Core Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/api/messages/process` | Process a WhatsApp message |
| `GET` | `/api/rates` | Query commodity rates |
| `GET` | `/api/rates?commodity=Potato&state=Bihar` | Filtered rates |
| `GET` | `/api/trends?commodity=Potato&market=Patna` | Price trends |

### Commodity Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/api/commodities` | List all commodities |
| `GET` | `/api/commodities/search?q=Man` | Search commodities |
| `GET` | `/api/commodities/{name}` | Commodity profile |
| `GET` | `/api/commodities/{name}/prices` | All prices for a commodity |
| `GET` | `/api/commodities/{name}/history` | Price history |
| `GET` | `/api/commodities/{name}/markets` | Markets selling this commodity |
| `GET` | `/api/commodities/{name}/states` | States with this commodity |

### User Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/api/users/subscribe` | Subscribe to price alerts |
| `GET` | `/api/users/{phone}` | Get user info |
| `DELETE` | `/api/users/{phone}/unsubscribe` | Unsubscribe |

### Scraping Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/api/scrape` | Scrape a single commodity |
| `POST` | `/api/scrape/full` | Full scrape (all commodities) |
| `POST` | `/api/scrape/metadata` | Scrape commodity lists |
| `GET` | `/api/scrape/status` | Check scraping progress |

### Utility Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/` | Health check + DB stats |
| `GET` | `/api/markets` | All markets |
| `GET` | `/api/states` | All states |
| `GET` | `/api/logs` | Request logs |

---

## Database Schema

### mandibhav.db

**`rates`** — Daily commodity prices from Agmarknet
| Column | Type | Description |
|--------|------|-------------|
| date | TEXT | Price date (YYYY-MM-DD) |
| state | TEXT | State name |
| district | TEXT | District name |
| market | TEXT | Mandi name |
| commodity | TEXT | Commodity (English) |
| variety | TEXT | Variety name |
| min_price | REAL | Min price (Rs/Quintal) |
| max_price | REAL | Max price (Rs/Quintal) |
| modal_price | REAL | Modal price (Rs/Quintal) |
| price_per_kg | REAL | Price per KG (derived) |
| unit | TEXT | Price unit |

**`users`** — WhatsApp subscribers
| Column | Type | Description |
|--------|------|-------------|
| phone | TEXT | WhatsApp ID (unique) |
| commodity | TEXT | Subscribed commodities (comma-separated) |
| market | TEXT | Preferred market |
| state | TEXT | Preferred state |
| language | TEXT | Preferred language |
| is_active | INTEGER | Subscription status |

**`commodities`** — Commodity master list
| Column | Type | Description |
|--------|------|-------------|
| group_name | TEXT | Category (Fruits, Vegetables, etc.) |
| commodity_name | TEXT | English name |
| last_checked_date | TEXT | Last scraped date |

### loggers.db

**`request_logs`** — HTTP request audit trail

---

## Setup & Running

### Prerequisites
- Python 3.11+
- Node.js 18+
- Firefox (for Playwright scraping)

### Installation

```bash
# Python
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
playwright install firefox

# Node.js
npm install

# Environment
cp .env.example .env  # Add your NVIDIA_API_KEY
```

### Running

**Option A: Both servers from Python (production)**
```bash
python main.py
```

**Option B: Separate terminals (development)**
```bash
# Terminal 1 — Python backend
export SKIP_NODE=1 && python main.py

# Terminal 2 — WhatsApp bridge
npm start
```

### First Run
On first start, the WhatsApp bridge will show a QR code — scan it with WhatsApp to connect.

---

## Supported Languages

Hindi, English, Bengali, Telugu, Marathi, Tamil, Gujarati, Kannada, Malayalam, Punjabi

---

## Error Handling Philosophy

The bot **never reveals errors** to users. If the AI fails, the user sees a natural, language-specific message like:

> 🌾 Abhi humari mandi se taza bhav aa rahe hain... Thoda intezaar karein aur phir se poochhein!

This keeps the experience smooth — the user thinks prices are loading, not that something broke.

---

## Tech Stack

| Component | Technology |
|-----------|-----------|
| WhatsApp | Baileys v7 (unofficial WhatsApp Web API) |
| Backend | FastAPI (Python) |
| AI | NVIDIA NIM (OpenAI-compatible API) |
| Database | SQLite (mandibhav.db + loggers.db) |
| Scraping | Playwright (Firefox, headless) |
| Data Source | [Agmarknet.gov.in](https://agmarknet.gov.in) |
