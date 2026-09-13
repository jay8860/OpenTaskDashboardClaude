# OpenTask Dashboard — SaaS Edition

A multi-tenant task management SaaS. Each organization gets its own isolated database and dashboard.

---

## 🚀 Deploy to Railway (One-Click)

### 1. Push to GitHub

```bash
cd dashboard/
git add .
git commit -m "Deploy: production-ready SaaS"
git push origin main
```

### 2. Create Railway Project

1. Go to [railway.app](https://railway.app) → New Project → Deploy from GitHub repo
2. Select this repo and set the **Root Directory** to `dashboard/`
3. Railway will auto-detect the `Dockerfile` and build it

### 3. Set Environment Variables in Railway

In Railway dashboard → your service → **Variables**, add:

| Variable | Required | Description |
|---|---|---|
| `SECRET_KEY` | ✅ Yes | Long random string for JWT + encrypting each org's Telegram/Gemini keys at rest. Generate: `python -c "import secrets; print(secrets.token_hex(32))"`. Rotating this invalidates login sessions **and** every org's saved integration secrets — they'd need to re-paste their tokens. |
| `ADMIN_USERNAME` / `ADMIN_PASSWORD` / `ADMIN_EMAIL` | Recommended | Platform superadmin login, seeded on startup. Defaults to `superadmin` / `admin123` if unset — change this. |
| `GEMINI_API_KEY` | Optional | Platform-wide fallback Gemini key, used only by orgs that haven't set their own under Settings → Integrations. Get one free at [aistudio.google.com](https://aistudio.google.com) |
| `PUBLIC_BASE_URL` | Recommended | Your deployed URL (e.g. `https://yourapp.up.railway.app`), used to build each org's Telegram webhook URL. Falls back to Railway's `RAILWAY_PUBLIC_DOMAIN` if unset. |
| `GOOGLE_CREDENTIALS_JSON` | Not used | Legacy Google Sheets sync from the original single-tenant dashboard was **removed** in the multi-tenant merge (a single shared service account doesn't fit a self-serve SaaS model). |
| `RAZORPAY_KEY_ID` | Optional | Razorpay payment integration |
| `RAZORPAY_KEY_SECRET` | Optional | Razorpay payment integration |

**No `TELEGRAM_BOT_TOKEN` or per-org `GEMINI_API_KEY` env vars here** — those are set by each organization themselves, from inside the app, at Settings → Integrations. See "Officer self-service setup" below.

### 4. Add a Volume (for SQLite persistence)

> Skip if using PostgreSQL in future. Required for SQLite.

1. Railway dashboard → your service → **Volumes** → Add Volume
2. Mount path: `/app/backend/data`

### 5. Create First Superadmin

After first deploy, run this in Railway's shell (or locally):

```bash
# In Railway shell:
python create_admin.py

# Or with custom credentials:
ADMIN_USERNAME=yourname ADMIN_PASSWORD=yourpassword ADMIN_EMAIL=you@example.com python create_admin.py
```

Default: `superadmin` / `admin123` — **change this immediately!**

---

## 💻 Run Locally

### Backend

```bash
cd backend/
pip install -r requirements.txt
cp ../.env.example .env   # then edit .env with your keys
uvicorn main:app --reload --port 8000
```

### Frontend (Dev)

```bash
cd frontend/
npm install
npm run dev   # runs on http://localhost:5173
```

### Frontend (Production Build)

```bash
cd frontend/
npm run build   # outputs to dist/ — served by FastAPI automatically
```

---

## 🏗 Architecture

- **Backend**: FastAPI + SQLAlchemy + SQLite (one DB per tenant)
- **Frontend**: React + Vite + TailwindCSS
- **Auth**: JWT tokens, multi-org support
- **Deployment**: Single Docker container (FastAPI serves React static files)

## 📁 Data Storage

- `backend/data/main.db` — global users, organizations, memberships
- `backend/data/tenants/tenant_<id>.db` — per-organization tasks, employees

---

## 🔑 User Flow

1. Any user visits `/register` → creates organization → gets own isolated dashboard
2. Login at `/login` → JWT token stored in browser
3. Superadmin logs in → `/admin/users` to manage all organizations

---

## 🔒 Authorization

Every `/api/*` request (other than login/register/health/the Telegram webhook)
must carry a valid JWT **and** an `X-Tenant-ID` header naming an org the
calling user actually belongs to (`main.py`'s `enforce_api_auth` middleware,
backed by `tenant_auth.py`) — a user's token for Org A is rejected with 403
if used against Org B's tenant_id. Per-user `module_access` (on
`Membership`, mirroring the original single-tenant dashboard's per-user
module permissions) additionally gates which nav sections a non-admin
member can call.

---

## 🧑‍💻 Officer self-service setup (Telegram + Gemini)

Nobody needs Railway or server access to use their own bot or AI key:

1. Register your org at `/register` and log in.
2. Go to **Settings → Integrations** in the sidebar (visible to org admins).
3. **Gemini**: follow the on-page steps to get a free key from
   [aistudio.google.com/app/apikey](https://aistudio.google.com/app/apikey),
   paste it, click Save.
4. **Telegram**: message **@BotFather** on Telegram, send `/newbot`, copy the
   token it gives you, paste it under Settings → Integrations, click
   **Save & Connect**. The webhook is registered with Telegram automatically
   — no manual setup, no bot process to deploy.
5. Message your new bot directly to create tasks (text or a photo, English
   or Hindi), `check <name>` to list someone's pending tasks, `complete
   <task number>` to close one, or reply to one of its own confirmations to
   edit/delete that task.

Each org's Telegram token and Gemini key are Fernet-encrypted
(`crypto_utils.py`) using a key derived from `SECRET_KEY`, and are never
shared across orgs — the Telegram webhook is looked up by
`tenant_id` + a random per-org secret, and Gemini calls always pass the
resolved org's key explicitly rather than any shared/global SDK state (see
`gemini_utils.py`, `telegram_logic.gemini_generate_text`).

---

## ✅ Ported from ReviewDashboard / TaskAdderBot, ⏳ what's next

This SaaS edition absorbed the single-tenant **ReviewDashboard**'s richer
feature set and the standalone **TaskAdderBot** Telegram bot, made
multi-tenant. Shipped in this pass:

- **Tasks**: attachments, unlimited ordered assignees, image uploads,
  Gemini-powered Executive Summary (per-org key)
- **Departments**: agenda points, meetings, data grids, document upload +
  Gemini analysis/comparison/task-suggestions (per-org key)
- **Employees** (enhanced schema: department links, active flag)
- **Reviews**: programs, sessions, action points, checklists
- **To-dos**, including "convert to a formal Task"
- **Analytics**: task health/bottleneck/workload rollups, dashboard overview
- **Audit log**
- **Telegram bot** as a per-org webhook (text/photo task creation, `check`,
  `complete`, reply-to-edit/delete)
- **Integrations settings page** with a step-by-step in-app guide

Not yet ported (data models exist in `tenant_models.py` for a low-friction
follow-up, but there's no router/UI yet):

- **Planner** (weekly calendar, iCloud CalDAV sync)
- **Field Visits** (draft pool + Gram Panchayat coverage map)
- **General Info** knowledge base
- **Backup** export / restore UI
- Bot: voice messages, creating calendar events by chat, Google Drive
  upload for non-image attachments (small images are stored inline;
  non-image files created via chat are described but not attached yet)

The legacy Google-Sheets two-way sync from the original single-tenant
dashboard (`ingester.py`) was intentionally **not** carried into this
merge — it depended on one shared Google service account for the whole
platform, which doesn't fit a model where each org brings its own
credentials.
