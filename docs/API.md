# Nagrik Setu — API Reference

Base URL: `http://localhost:5000/api`  
Error Format: `{ "message": "<human readable>", "code": "<MACHINE_CODE>" }`

---

## Health

### `GET /api/health`
Returns service and PostgreSQL connectivity status.
- **200:** `{ "status": "ok", "service": "nagrik-setu-api", "database": "connected" }`

---

## Authentication

### `POST /api/auth/register` *(rate-limited)*
Register a new citizen account (`role` is always `"citizen"`).
- **Body:** `{ "name": "Asha Devi", "email": "asha@example.com", "password": "Password123!", "phone": "9876543210" }`
- **201:** `{ "token": "<jwt>", "user": { "id", "name", "email", "phone", "role", "department", "createdAt" } }`
- **409:** `{ "message": "Email already registered", "code": "EMAIL_EXISTS" }`

### `POST /api/auth/login` *(rate-limited)*
- **Body:** `{ "email": "...", "password": "..." }`
- **200:** `{ "token": "<jwt>", "user": { ... } }`
- **401:** `{ "message": "Invalid credentials", "code": "INVALID_CREDENTIALS" }`

### `GET /api/auth/me` *(Bearer JWT required)*
- **200:** `{ "user": { ... } }`

---

## Grievances

### `POST /api/grievances` *(Bearer JWT required)*
Accepts `application/json` or `multipart/form-data` (optional `images` files, JPEG/PNG/WebP).
- **Body:** `{ "title", "description", "category?", "location?", "citizenPhone?", "privacyConsent?" }`
- **201:** `{ "grievance": { "id", "trackingId": "NS-2026-0001", "status": "submitted", "aiClassification", "aiSummary", "aiKeyDetails", "aiPath": "ai" | "fallback", ... } }`

### `GET /api/grievances` *(Bearer JWT required)*
Citizens see only their own reports; admins/department staff see all (or department-scoped).
- **Query:** `status`, `priority`, `category`, `department`, `search`, `page`, `limit`
- **200:** `{ "grievances": [...], "pagination": { "total", "page", "limit", "pages" } }`

### `GET /api/grievances/stats` *(Bearer JWT required)*
- **200:** `{ "total", "submitted", "inReview", "inProgress", "resolved", "escalated", "highPriority", "aiClassified", "pendingReview", "resolutionRate", "categoryStats": [{ "name", "count" }], "priorityStats": [{ "name", "count" }], "monthlyTrends": [{ "name", "count", "resolved" }], "departmentStats": [{ "name", "total", "resolved" }] }`

### `GET /api/grievances/:id` *(Bearer JWT required)*
- **200:** `{ "grievance": { ... } }` (`auditTrail` and `authorityReport` included only for `admin`/`department`).

### `GET /api/grievances/track/:trackingId` *(Public)*
Returns citizen-visible status history only (no internal notes, audit logs, or citizen PII).
- **200:** `{ "grievance": { "trackingId", "title", "category", "department", "priority", "status", "aiSummary", "caseHistory", ... } }`

### `PATCH /api/grievances/:id/status` *(admin / department)*
- **Body:** `{ "status": "submitted|in-review|in-progress|resolved|escalated|reopened|closed", "note?", "reason?" }`

### `PATCH /api/grievances/:id/assign` *(admin)*
- **Body:** `{ "department": "Public Works|Sanitation|Water Authority|Electricity Board|Municipal Safety|Manual Review Desk" }`

### `PATCH /api/grievances/:id/escalate` *(admin)*
- **Body:** `{ "note?" }`

### `PATCH /api/grievances/:id/reopen` *(admin / department)*
- **Body:** `{ "note?" }`

---

## Gemini AI Endpoints *(rate-limited, PII-masked, fallback-safe)*

### `POST /api/ai/classify` *(Bearer JWT required)*
- **Body:** JSON `{ "title", "description", "location?" }` or `multipart/form-data` with optional `images`
- **200:** `{ "category", "suggestedDepartment", "priority", "confidence", "confidenceBand", "requiresHumanReview", "detectedLanguage", "reason", "summary", "keyDetails", "aiPath": "ai" | "fallback", "timestamp" }`

### `POST /api/ai/check-duplicate` *(Bearer JWT required)*
Prefilters recent open reports by keyword overlap, then compares via Gemini.
- **Body:** `{ "title", "description", "category?", "location?" }`
- **200:** `{ "isDuplicate", "similarity", "reason?", "existingGrievance?", "aiPath": "ai" | "fallback" }`

### `POST /api/ai/draft-complaint` *(Bearer JWT required)*
Converts rough Hindi/Hinglish/English text into a clear, formal complaint.
- **Body:** `{ "text", "tone": "Formal|Urgent|Simple|Government Application" }`
- **200:** `{ "formalTitle", "formalDescription", "suggestedCategory", "suggestedDepartment", "languageDetected", "aiPath": "ai" | "fallback" }`

### `POST /api/ai/authority-report` *(admin / department)*
Generates a formal briefing report for sharing with the relevant authority.
- **Body:** `{ "grievanceId": 1, "context?" }`
- **200:** `{ "report", "summary", "recommendedAction", "aiPath": "ai" | "fallback" }`

### `POST /api/ai/chat` *(Public)*
Scoped assistant for civic reporting/tracking help; refuses unrelated topics.
- **Body:** `{ "message", "history?": [{ "role": "user|assistant", "text" }] }`
- **200:** `{ "reply", "outOfScope", "suggestedAction?", "aiPath": "ai" | "fallback" }`
