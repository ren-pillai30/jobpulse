import argparse
import asyncio
import json
import os
import sys

from .db import Database


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="jobpulse")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("init-db")
    validate = sub.add_parser("validate")
    validate.add_argument("webhook")
    run = sub.add_parser("run")
    run.add_argument("--mode", choices=["fast", "sweep", "discover", "cleanup"], default="fast")
    sub.add_parser("discover")
    sub.add_parser("cleanup")
    sub.add_parser("report")
    sub.add_parser("export-labels")
    sub.add_parser("eval")
    sub.add_parser("serve")
    return parser


def cli():
    db = None
    try:
        args = build_parser().parse_args()
        db = Database(os.environ.get("DATABASE_URL", "sqlite:///./jobpulse.db"))

        if args.command == "init-db":
            db.init_db()
            print("Database initialized")
        elif args.command == "validate":
            from .config import validate_discord_webhook

            print("valid" if validate_discord_webhook(args.webhook) else "invalid")
        elif args.command == "run":
            db.init_db()
            from .config import Settings
            from .pipeline import Pipeline

            print(json.dumps(asyncio.run(Pipeline(db, Settings()).run(args.mode))))
        elif args.command == "discover":
            db.init_db()
            from .discover import discover_sources

            print(json.dumps(asyncio.run(discover_sources(db))))
        elif args.command == "cleanup":
            db.init_db()
            print(json.dumps(db.prune()))
        elif args.command == "report":
            db.init_db()
            print(json.dumps(db.fetchall("SELECT mode, started_at, completed_at, jobs_discovered, alerts_dispatched FROM runs ORDER BY started_at DESC LIMIT 20"), default=str))
        elif args.command == "serve":
            import uvicorn
            from .api import app

            uvicorn.run(app, host="0.0.0.0", port=8000, reload=False)
    except (KeyboardInterrupt, asyncio.CancelledError):
        if db is not None:
            db.close()
        print("Interrupted by user.", file=sys.stderr, flush=True)
        raise SystemExit(130) from None


def __getattr__(name: str):
    if name == "app":
        from .api import app

        return app
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

