# 11. Deployment

The recommended setup splits the two halves: backend on **Render**,
frontend on **Vercel**. Both platforms have free tiers that fit this
project.

## Architecture

```
[ Vercel — frontend ]      [ Render — backend ]
  https://my-app.vercel.app   https://my-app.onrender.com
            │                          ▲
            └─── HTTPS JSON ───────────┘
                  /api/...
```

The frontend never recomputes HOS rules. The backend is the single
source of truth.

---

## Backend on Render

### Service settings

| Field | Value |
|---|---|
| **Repository** | your GitHub repo |
| **Branch** | `main` |
| **Root Directory** | `backend` |
| **Runtime** | `Python 3` (pinned to 3.13.2 via `runtime.txt`) |
| **Build Command** | `pip install -r requirements.txt && python manage.py migrate` |
| **Start Command** | `gunicorn core.wsgi:application --bind 0.0.0.0:$PORT --workers 2 --timeout 60` |

### Environment variables

| Key | Required | Example | Notes |
|---|---|---|---|
| `SECRET_KEY` | yes | `<50 random chars>` | Generate with `python -c "import secrets; print(secrets.token_urlsafe(50))"`. |
| `DEBUG` | yes | `False` | Mandatory in production. |
| `ALLOWED_HOSTS` | yes | `my-app.onrender.com` | No scheme, no slash. Comma-separated for multiple. |
| `CORS_ALLOWED_ORIGINS` | yes | `https://my-app.vercel.app` | Full URL with `https://`, no trailing slash. Comma-separated for multiple. |
| `CORS_ALLOWED_ORIGIN_REGEXES` | optional | `^https:\/\/.*-myteam\.vercel\.app$` | Useful for Vercel preview URLs. |
| `PYTHON_VERSION` | optional | `3.13.2` | Render also reads `runtime.txt`. |

### Notes on `--timeout 60`

The trip-planning endpoint chains:

1. Two Nominatim geocoding calls (~ 200 ms each).
2. Two OSRM routing calls (~ 1 s each on cold start).

Plus the planner walking the timeline. Without `--timeout 60`, gunicorn
kills workers at the default 30 s and breaks legitimate requests on
slow days. Increase further if needed.

### `runtime.txt`

The file `backend/runtime.txt` pins Python:

```
python-3.13.2
```

Render reads this automatically and avoids defaulting to the latest
3.14, which has minor incompatibilities with Django 6 binary wheels.

### `requirements.txt`

```
asgiref==3.11.1
Django==6.0.4
django-cors-headers==4.9.0
djangorestframework==3.17.1
gunicorn==23.0.0
sqlparse==0.5.5
tzdata==2026.2
```

### Deploy steps

1. Push the repo to GitHub. Make it public or grant Render access.
2. Render Dashboard → **New** → **Web Service** → connect the repo.
3. Fill the service settings table above and the env vars.
4. **Save Changes**, then **Manual Deploy** → **Deploy latest commit**.
5. After the build succeeds, hit `https://<your-app>.onrender.com/api/health/`
   — should return `{"status": "ok"}`.

### Common Render errors

| Error | Cause | Fix |
|---|---|---|
| `Could not open requirements file` | Root Directory not set to `backend`. | Settings → Build & Deploy → set Root Directory. |
| `Invalid HTTP_HOST header: '...onrender.com'` | `ALLOWED_HOSTS` env var missing or wrong. | Add the exact hostname (no scheme). |
| `404 on /trips/plan/` (no `/api/`) | Frontend `VITE_API_URL` is missing the `/api` suffix. | Set `VITE_API_URL=https://...onrender.com/api` on Vercel. |
| `502 Bad Gateway` on first request | Render free tier sleeps after 15 min idle. | First request wakes it up; subsequent calls are fast. |

---

## Frontend on Vercel

### Project settings

| Field | Value |
|---|---|
| **Framework Preset** | Vite |
| **Root Directory** | `frontend` |
| **Build Command** | `npm run build` (auto) |
| **Output Directory** | `dist` (auto) |
| **Install Command** | `npm install` (auto) |

### Environment variable

| Key | Value | Scope |
|---|---|---|
| `VITE_API_URL` | `https://<your-render-app>.onrender.com/api` | Production, Preview, Development |

⚠️ Two non-negotiable details:

- **The prefix `VITE_` is mandatory.** Vite only exposes vars that start
  with it to the client bundle.
- **The value must end in `/api`** (no trailing slash). The frontend
  client concatenates paths like `/trips/plan/` and `/health/` directly.

### Deploy steps

1. Vercel Dashboard → **Add New** → **Project** → import the repo.
2. Set Root Directory = `frontend`. Vercel auto-detects Vite.
3. Add `VITE_API_URL` for the three scopes.
4. Click **Deploy**.

Once deployed:
- Take note of `https://<your-app>.vercel.app`.
- Go back to Render → update `CORS_ALLOWED_ORIGINS` to include the
  Vercel URL.
- Redeploy the backend so the CORS change takes effect.

---

## Recommended deploy order

To avoid chicken-and-egg between CORS and frontend URL:

1. **Render first** with `CORS_ALLOWED_ORIGINS=*` (temporarily) to
   confirm the API responds.
2. **Note the URL** `https://<your-app>.onrender.com`.
3. **Vercel**: configure `VITE_API_URL` pointing to that URL and deploy.
4. **Note the Vercel URL** `https://<your-app>.vercel.app`.
5. **Back to Render**: set `CORS_ALLOWED_ORIGINS` to the actual Vercel
   URL and redeploy.

---

## Local environment files

`backend/.env.example` and `frontend/.env.example` document the same
variables for local development. To use them:

```bash
# Backend
cd backend
cp .env.example .env
# edit .env with your local overrides

# Frontend
cd ../frontend
cp .env.example .env
# default already targets http://localhost:8000/api
```

The backend currently reads env vars directly via `os.environ`. To
auto-load `.env` locally without exporting variables manually, install
`python-dotenv` and add `load_dotenv()` in `manage.py` and `wsgi.py`
(documented in [12-future-enhancements.md](12-future-enhancements.md)).
