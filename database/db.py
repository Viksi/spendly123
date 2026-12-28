import sqlite3
from contextlib import closing
from datetime import date
from pathlib import Path

from flask import current_app, has_app_context
from werkzeug.security import generate_password_hash

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "spendly.db"

# (amount, category, description), oldest first. Total: 346.24
SEED_EXPENSES = [
    (120.00, "Bills", "Electricity bill"),
    (45.00, "Transport", "Monthly bus pass"),
    (12.50, "Food", "Lunch"),
    (35.50, "Health", "Pharmacy"),
    (15.99, "Entertainment", "Movie ticket"),
    (79.95, "Shopping", "Running shoes"),
    (27.30, "Food", "Groceries"),
    (10.00, "Other", "Gift wrap"),
]


def get_db():
    """Return a new SQLite connection. The caller must close it."""
    path = DEFAULT_DB_PATH
    if has_app_context():
        path = current_app.config.get("DATABASE", DEFAULT_DB_PATH)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    """Create all tables. Safe to call repeatedly."""
    with closing(get_db()) as conn, conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                name          TEXT NOT NULL,
                email         TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                created_at    TEXT DEFAULT (datetime('now'))
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS expenses (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id     INTEGER NOT NULL REFERENCES users(id),
                amount      REAL NOT NULL,
                category    TEXT NOT NULL,
                date        TEXT NOT NULL,
                description TEXT,
                created_at  TEXT DEFAULT (datetime('now'))
            )
        """)


def seed_db():
    """Insert the demo user and expenses if there are no users yet."""
    with closing(get_db()) as conn, conn:
        # Lock before checking so two processes cannot both seed.
        conn.execute("BEGIN IMMEDIATE")
        if conn.execute("SELECT 1 FROM users LIMIT 1").fetchone():
            return

        user_id = conn.execute(
            "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
            ("Demo User", "demo@spendly.com", generate_password_hash("demo123")),
        ).lastrowid

        # Spread from the 1st to today, so no expense is in the future.
        today = date.today()
        last = len(SEED_EXPENSES) - 1
        rows = [
            (
                user_id,
                amount,
                category,
                today.replace(day=1 + (today.day - 1) * i // last).isoformat(),
                description,
            )
            for i, (amount, category, description) in enumerate(SEED_EXPENSES)
        ]
        conn.executemany(
            "INSERT INTO expenses (user_id, amount, category, date, description) "
            "VALUES (?, ?, ?, ?, ?)",
            rows,
        )


def create_user(name, email, password):
    """Insert a user and return the new id.

    The email is trimmed and lowercased. Raises sqlite3.IntegrityError if it
    is already registered.
    """
    email = email.strip().lower()
    password_hash = generate_password_hash(password)
    with closing(get_db()) as conn, conn:
        return conn.execute(
            "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
            (name, email, password_hash),
        ).lastrowid


def get_user_by_email(email):
    """Return the user row for an email, or None.

    The email is trimmed and lowercased to match create_user().
    """
    with closing(get_db()) as conn:
        return conn.execute(
            "SELECT id, name, email, password_hash, created_at "
            "FROM users WHERE email = ?",
            (email.strip().lower(),),
        ).fetchone()
