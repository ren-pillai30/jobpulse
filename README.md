# JobPulse

Autonomous tech role intelligence pipeline for Indian and global early-career roles.

## Local setup

```powershell
python -m pip install -r requirements.txt
python -m jobpulse init-db
python -m unittest discover -s tests -v
python -m jobpulse serve
```

Set `DATABASE_URL` to a Neon PostgreSQL `-pooler` URL or keep the default SQLite database for local use.

## Vercel frontend

Set the Vercel project root to `web` and configure `DATABASE_URL` in the Vercel project environment. The frontend calls same-origin `/api/*` serverless functions, which access Neon directly; no Python FastAPI server is needed. Initialize the Neon schema once with `python -m jobpulse init-db` before using the endpoints. `RESEND_API_KEY` and `ADMIN_DISCORD_WEBHOOK_URL` are optional for test notifications. `VITE_API_BASE_URL` is optional and defaults to the current origin.
