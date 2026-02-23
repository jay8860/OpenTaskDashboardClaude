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
| `SECRET_KEY` | ✅ Yes | Long random string for JWT. Generate: `python -c "import secrets; print(secrets.token_hex(32))"` |
| `GEMINI_API_KEY` | Optional | For AI Executive Summary. Get free at [aistudio.google.com](https://aistudio.google.com) |
| `GOOGLE_CREDENTIALS_JSON` | Optional | Google Sheets integration (paste full service account JSON) |
| `RAZORPAY_KEY_ID` | Optional | Razorpay payment integration |
| `RAZORPAY_KEY_SECRET` | Optional | Razorpay payment integration |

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
