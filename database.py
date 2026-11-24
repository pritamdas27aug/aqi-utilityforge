"""SQLite account, household-profile, and persistent-session storage."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator

from security import (
    create_session_token,
    decrypt_profile_details,
    encrypt_profile_details,
    hash_password,
    hash_session_token,
    password_matches,
)

PROJECT_FOLDER = Path(__file__).resolve().parent
DATABASE_FILE = PROJECT_FOLDER / "data" / "utilityforge.db"


def connect_to_database() -> sqlite3.Connection:
    DATABASE_FILE.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DATABASE_FILE, timeout=15)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA journal_mode = WAL")
    return connection


@contextmanager
def database_connection() -> Iterator[sqlite3.Connection]:
    connection = connect_to_database()
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def initialize_database() -> None:
    with database_connection() as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                display_name TEXT NOT NULL,
                password_salt TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS family_profiles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                owner_user_id INTEGER NOT NULL,
                member_name TEXT NOT NULL,
                encrypted_details TEXT NOT NULL,
                is_primary INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(owner_user_id) REFERENCES users(id) ON DELETE CASCADE
            )
        """)
        # New table: existing account/profile rows are left untouched.
        connection.execute("""
            CREATE TABLE IF NOT EXISTS auth_sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                owner_user_id INTEGER NOT NULL,
                token_hash TEXT NOT NULL UNIQUE,
                expires_at TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(owner_user_id) REFERENCES users(id) ON DELETE CASCADE
            )
        """)
        connection.execute("CREATE INDEX IF NOT EXISTS idx_sessions_hash ON auth_sessions(token_hash)")
        connection.execute("CREATE INDEX IF NOT EXISTS idx_sessions_expiry ON auth_sessions(expires_at)")
        connection.execute("""
            CREATE TABLE IF NOT EXISTS indoor_readings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                owner_user_id INTEGER NOT NULL,
                location_name TEXT NOT NULL,
                location_type TEXT NOT NULL,
                pm25 REAL,
                pm10 REAL,
                device_aqi REAL,
                source_label TEXT NOT NULL DEFAULT 'Manual reading',
                notes TEXT NOT NULL DEFAULT '',
                recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(owner_user_id) REFERENCES users(id) ON DELETE CASCADE
            )
        """)
        connection.execute("CREATE INDEX IF NOT EXISTS idx_indoor_readings_owner_time ON indoor_readings(owner_user_id, recorded_at DESC)")


def create_account(username: str, display_name: str, password: str, age: int, city: str, state: str, medical_notes: str) -> int:
    username_clean = username.strip().lower()
    name_clean = display_name.strip()
    if not username_clean or not name_clean:
        raise ValueError("Enter your name and a username.")
    if len(username_clean) < 3:
        raise ValueError("Your username must contain at least 3 characters.")
    if len(password) < 12:
        raise ValueError("Choose a password with at least 12 characters.")
    if not city.strip() or not state.strip():
        raise ValueError("Enter the city and state for your profile.")
    if not 1 <= int(age) <= 120:
        raise ValueError("Enter an age between 1 and 120.")
    salt, saved_hash = hash_password(password)
    details = {
        "member_name": name_clean,
        "relationship": "You",
        "age": int(age),
        "city": city.strip(),
        "state": state.strip(),
        "medical_notes": medical_notes.strip(),
    }
    encrypted = encrypt_profile_details(details)
    try:
        with database_connection() as connection:
            cursor = connection.execute(
                "INSERT INTO users (username, display_name, password_salt, password_hash) VALUES (?, ?, ?, ?)",
                (username_clean, name_clean, salt, saved_hash),
            )
            user_id = int(cursor.lastrowid)
            connection.execute(
                "INSERT INTO family_profiles (owner_user_id, member_name, encrypted_details, is_primary) VALUES (?, ?, ?, 1)",
                (user_id, "Primary profile", encrypted),
            )
            return user_id
    except sqlite3.IntegrityError as error:
        raise ValueError("That username is already registered. Choose another one or sign in.") from error


def sign_in(username: str, password: str) -> dict[str, Any] | None:
    with database_connection() as connection:
        row = connection.execute(
            "SELECT id, username, display_name, password_salt, password_hash FROM users WHERE username = ?",
            (username.strip().lower(),),
        ).fetchone()
    if row is None or not password_matches(password, row["password_salt"], row["password_hash"]):
        return None
    return {"id": int(row["id"]), "username": row["username"], "display_name": row["display_name"]}


def create_auth_session(user_id: int, remember_me: bool = True) -> tuple[str, datetime]:
    token = create_session_token()
    expires = datetime.now(timezone.utc) + timedelta(days=30 if remember_me else 1)
    with database_connection() as connection:
        connection.execute(
            "INSERT INTO auth_sessions (owner_user_id, token_hash, expires_at) VALUES (?, ?, ?)",
            (user_id, hash_session_token(token), expires.isoformat()),
        )
        connection.execute("DELETE FROM auth_sessions WHERE expires_at <= ?", (datetime.now(timezone.utc).isoformat(),))
    return token, expires


def get_user_for_session(token: str | None) -> dict[str, Any] | None:
    if not token:
        return None
    token_hash = hash_session_token(token)
    now = datetime.now(timezone.utc).isoformat()
    with database_connection() as connection:
        row = connection.execute(
            "SELECT users.id, users.username, users.display_name FROM auth_sessions "
            "JOIN users ON users.id = auth_sessions.owner_user_id "
            "WHERE auth_sessions.token_hash = ? AND auth_sessions.expires_at > ?",
            (token_hash, now),
        ).fetchone()
    if row is None:
        return None
    return {"id": int(row["id"]), "username": row["username"], "display_name": row["display_name"]}


def delete_auth_session(token: str | None) -> None:
    if not token:
        return
    with database_connection() as connection:
        connection.execute("DELETE FROM auth_sessions WHERE token_hash = ?", (hash_session_token(token),))


def get_family_profiles(owner_user_id: int) -> list[dict[str, Any]]:
    with database_connection() as connection:
        rows = connection.execute(
            "SELECT id, encrypted_details, is_primary FROM family_profiles WHERE owner_user_id = ? ORDER BY is_primary DESC, id",
            (owner_user_id,),
        ).fetchall()
    result: list[dict[str, Any]] = []
    for row in rows:
        details = decrypt_profile_details(row["encrypted_details"])
        details.setdefault("gender", "Prefer not to say")
        result.append({"id": int(row["id"]), "is_primary": bool(row["is_primary"]), "relationship": details.get("relationship", "Family member"), **details})
    return result


def _validate_profile(member_name: str, age: int, city: str, state: str) -> None:
    if not member_name.strip() or not city.strip() or not state.strip():
        raise ValueError("Enter the family member's name, city, and state.")
    if not 1 <= int(age) <= 120:
        raise ValueError("Enter an age between 1 and 120.")


def add_family_profile(owner_user_id: int, member_name: str, age: int, city: str, state: str, medical_notes: str, relationship: str = "Family member", gender: str = "Prefer not to say") -> int:
    _validate_profile(member_name, age, city, state)
    details = {
        "member_name": member_name.strip(), "relationship": relationship.strip() or "Family member",
        "age": int(age), "city": city.strip(), "state": state.strip(), "medical_notes": medical_notes.strip(),
        "gender": gender.strip() or "Prefer not to say",
    }
    encrypted = encrypt_profile_details(details)
    with database_connection() as connection:
        cursor = connection.execute(
            "INSERT INTO family_profiles (owner_user_id, member_name, encrypted_details, is_primary) VALUES (?, ?, ?, 0)",
            (owner_user_id, "Family member", encrypted),
        )
        return int(cursor.lastrowid)


def update_family_profile(owner_user_id: int, profile_id: int, member_name: str, age: int, city: str, state: str, medical_notes: str, relationship: str = "Family member", gender: str = "Prefer not to say") -> bool:
    _validate_profile(member_name, age, city, state)
    details = {
        "member_name": member_name.strip(), "relationship": relationship.strip() or "Family member",
        "age": int(age), "city": city.strip(), "state": state.strip(), "medical_notes": medical_notes.strip(),
        "gender": gender.strip() or "Prefer not to say",
    }
    encrypted = encrypt_profile_details(details)
    with database_connection() as connection:
        cursor = connection.execute(
            "UPDATE family_profiles SET encrypted_details = ? WHERE id = ? AND owner_user_id = ?",
            (encrypted, profile_id, owner_user_id),
        )
        return cursor.rowcount > 0


def add_indoor_reading(
    owner_user_id: int,
    location_name: str,
    location_type: str,
    pm25: float | None,
    pm10: float | None,
    device_aqi: float | None,
    source_label: str,
    notes: str = "",
) -> int:
    if not location_name.strip():
        raise ValueError("Enter a room or vehicle name.")
    if pm25 is None and pm10 is None and device_aqi is None:
        raise ValueError("Enter at least one reading: PM2.5, PM10, or the AQI shown by your device.")
    with database_connection() as connection:
        cursor = connection.execute(
            """INSERT INTO indoor_readings
               (owner_user_id, location_name, location_type, pm25, pm10, device_aqi, source_label, notes)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (owner_user_id, location_name.strip(), location_type, pm25, pm10, device_aqi,
             source_label.strip() or "Manual reading", notes.strip()),
        )
        return int(cursor.lastrowid)


def get_indoor_readings(owner_user_id: int, location_name: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
    with database_connection() as connection:
        if location_name:
            rows = connection.execute(
                """SELECT id, location_name, location_type, pm25, pm10, device_aqi,
                          source_label, notes, recorded_at
                   FROM indoor_readings WHERE owner_user_id = ? AND location_name = ?
                   ORDER BY recorded_at DESC, id DESC LIMIT ?""",
                (owner_user_id, location_name, max(1, min(limit, 100))),
            ).fetchall()
        else:
            rows = connection.execute(
                """SELECT id, location_name, location_type, pm25, pm10, device_aqi,
                          source_label, notes, recorded_at
                   FROM indoor_readings WHERE owner_user_id = ?
                   ORDER BY recorded_at DESC, id DESC LIMIT ?""",
                (owner_user_id, max(1, min(limit, 100))),
            ).fetchall()
    return [dict(row) for row in rows]


def remove_family_profile(owner_user_id: int, profile_id: int) -> bool:
    with database_connection() as connection:
        cursor = connection.execute(
            "DELETE FROM family_profiles WHERE id = ? AND owner_user_id = ? AND is_primary = 0",
            (profile_id, owner_user_id),
        )
        return cursor.rowcount > 0
