# Nagrik Setu

> **Report it. Route it. Resolve it.**  
> *Bridge between citizens and authorities — Smart Civic Issue Reporting (MLH Hackdays 3.0, Problem Statement 04).*

---

## Problem
Citizens face fragmented channels when reporting everyday civic issues—damaged roads, overflowing garbage, water leakage, and broken streetlights. Reports often lack clear department routing, arrive in mixed Hindi/Hinglish/English, contain duplicate filings for the same street, and give citizens zero visibility after submission.

## Solution
**Nagrik Setu** provides a unified citizen-to-authority portal where **Google Gemini** powers core triage, drafting, deduplication, and authority briefing workflows—while keeping human officers in control of final routing and resolution, and masking PII before any text leaves the server.

---

## Key Features
- **Multimodal Issue Reporting:** Citizens submit text (English, Hindi, or Hinglish), optional location/GPS coordinates, and optional photo evidence.
- **Real-Time Gemini Triage & Summary:** Classifies category, suggested department, priority, confidence, language, reasoning, summary, and key details.
- **Duplicate Warning:** Prefilters recent open reports in the same category/area and uses Gemini to warn citizens before duplicate submission.
- **Complaint Drafting Helper:** Converts rough Hindi/Hinglish/English notes into a structured, formal civic complaint.
- **Scoped Assistant Chat:** Answers filing/tracking questions and refuses unrelated topics.
- **Public Tracking (`NS-YYYY-XXXX`):** Concurrency-safe PostgreSQL sequence IDs with citizen-visible status history (hiding internal notes and audit logs).
- **Admin & Department Console:** Filter/search reports, inspect AI reasoning & confidence, update status, assign departments, view analytics & real-coordinate maps, and generate **one-click Authority-Ready Reports** (copy or `.txt` download).
- **Privacy & Resilience:** Masks phone numbers, emails, ID-like numbers, PIN codes, and house numbers before calling Gemini; automatically falls back to deterministic keyword rules (`aiPath: "fallback"`) if Gemini is unavailable.

---

## How Gemini Is Used
1. **Classification & Key-Detail Extraction (`/api/ai/classify`, `/api/grievances`):** Structured JSON output (`google-genai` + Pydantic schema) from text, location, and optional image bytes.
2. **Duplicate Detection (`/api/ai/check-duplicate`):** Keyword prefilter narrows open reports, then Gemini evaluates whether the new report describes the same incident.
3. **Complaint Drafting Helper (`/api/ai/draft-complaint`):** Rewrites rough multilingual citizen notes into formal complaints.
4. **Authority-Ready Report (`/api/ai/authority-report`):** Generates a concise formal briefing for department action.
5. **Scoped Civic Assistant (`/api/ai/chat`):** System-prompted assistant strictly scoped to Nagrik Setu reporting and tracking.

---

## Tech Stack
- **Backend:** Python, Flask (App Factory + Blueprints), Flask-SQLAlchemy, Flask-Migrate (Alembic), PostgreSQL (`JSONB`, `SEQUENCE`), Pydantic, PyJWT, bcrypt, Flask-Limiter, Flask-CORS, `google-genai`, Gunicorn, pytest, ruff, black.
- **Frontend:** React 19, Vite 7, React Router, Axios, Recharts, Leaflet / React-Leaflet, Lucide Icons, ESLint, Prettier.
- **Infrastructure:** Docker Compose (PostgreSQL 16).

---

## Local Setup

### 1. Database (PostgreSQL)
Using Docker:
```bash
docker compose up -d postgres
```
Or point `DATABASE_URL` in `backend/.env` to a local PostgreSQL instance.

### 2. Backend (`backend/`)
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate  |  macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # Fill in DATABASE_URL, JWT_SECRET, GEMINI_API_KEY, GEMINI_MODEL, SEED_* vars
flask db upgrade
python scripts/seed.py
python wsgi.py
```

### 3. Frontend (`frontend/`)
```bash
cd frontend
cp .env.example .env   # VITE_API_BASE_URL=http://localhost:5000/api
npm install
npm run dev
```

### 4. Tests & Linters
```bash
cd backend
pytest -v
ruff check .
black --check .

cd ../frontend
npm run lint
npm run build
```

---

## API Overview
See [docs/API.md](docs/API.md) for full request/response contracts covering `/api/health`, `/api/auth/*`, `/api/grievances/*`, and `/api/ai/*`.

---

## Project Structure
```text
nagrik-setu/
  README.md
  docker-compose.yml
  docs/
    API.md
  backend/
    wsgi.py
    requirements.txt
    pyproject.toml
    .env.example
    migrations/
    scripts/seed.py
    tests/
    app/
      __init__.py
      config.py
      extensions.py
      models/
      schemas/
      api/
      services/
        grievance_service.py
        ai/
        privacy/
      utils/
  frontend/
    .env.example
    eslint.config.js
    src/
      app/
      features/
      components/
      services/
      i18n/
      styles/
```
