from .db import Database


def initialize(database_url: str = "sqlite:///./jobpulse.db") -> Database:
    db = Database(database_url)
    db.init_db()
    return db
