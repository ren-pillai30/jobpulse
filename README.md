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
