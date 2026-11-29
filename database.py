"""SQLite account, household-profile, and persistent-session storage."""

from __future__ import annotations

import re
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from security import (
    create_session_token,
    decrypt_profile_details,
    encrypt_profile_details,
    hash_password,
    hash_reset_token,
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


def _inserted_id(cursor: sqlite3.Cursor) -> int:
    row_id = cursor.lastrowid
    if row_id is None:
        raise RuntimeError("The database did not return an inserted row id.")
    return int(row_id)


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
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_indoor_readings_owner_time ON indoor_readings(owner_user_id, recorded_at DESC)"
        )
        connection.execute("""
            CREATE TABLE IF NOT EXISTS notifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                owner_user_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                body TEXT NOT NULL,
                aqi REAL,
                category TEXT NOT NULL DEFAULT '',
                location_label TEXT NOT NULL DEFAULT '',
                provider TEXT NOT NULL DEFAULT '',
                is_read INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(owner_user_id) REFERENCES users(id) ON DELETE CASCADE
            )
        """)
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_notifications_owner_time ON notifications(owner_user_id, created_at DESC, id DESC)"
        )
        # Older databases predate these account columns; add them without touching existing rows.
        user_columns = {row["name"] for row in connection.execute("PRAGMA table_info(users)").fetchall()}
        if "recovery_question" not in user_columns:
            connection.execute("ALTER TABLE users ADD COLUMN recovery_question TEXT NOT NULL DEFAULT ''")
        if "recovery_answer_salt" not in user_columns:
            connection.execute("ALTER TABLE users ADD COLUMN recovery_answer_salt TEXT NOT NULL DEFAULT ''")
        if "recovery_answer_hash" not in user_columns:
            connection.execute("ALTER TABLE users ADD COLUMN recovery_answer_hash TEXT NOT NULL DEFAULT ''")
        connection.execute("""
            CREATE TABLE IF NOT EXISTS password_reset_tokens (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                owner_user_id INTEGER NOT NULL,
                token_hash TEXT NOT NULL UNIQUE,
                expires_at TEXT NOT NULL,
                used_at TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(owner_user_id) REFERENCES users(id) ON DELETE CASCADE
            )
        """)
        connection.execute("CREATE INDEX IF NOT EXISTS idx_password_resets_hash ON password_reset_tokens(token_hash)")
        connection.execute("CREATE INDEX IF NOT EXISTS idx_password_resets_expiry ON password_reset_tokens(expires_at)")
        reset_columns = {
            row["name"] for row in connection.execute("PRAGMA table_info(password_reset_tokens)").fetchall()
        }
        if "attempts" not in reset_columns:
            connection.execute("ALTER TABLE password_reset_tokens ADD COLUMN attempts INTEGER NOT NULL DEFAULT 0")


def _normalise_answer(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip().casefold()


def _prepare_recovery(question: Any, answer: Any) -> tuple[str, str, str]:
    question_clean = re.sub(r"\s+", " ", str(question or "")).strip()
    answer_clean = _normalise_answer(answer)
    if len(question_clean) < 5:
        raise ValueError("Enter a recovery question of at least 5 characters.")
    if len(answer_clean) < 2:
        raise ValueError("Enter a recovery answer of at least 2 characters.")
    answer_salt, answer_hash = hash_password(answer_clean)
    return question_clean, answer_salt, answer_hash


def create_account(
    username: str,
    display_name: str,
    password: str,
    age: int,
    city: str,
    state: str,
    medical_notes: str,
    recovery_question: str,
    recovery_answer: str,
) -> int:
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
    question_clean, answer_salt, answer_hash = _prepare_recovery(recovery_question, recovery_answer)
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
                "INSERT INTO users (username, display_name, password_salt, password_hash, recovery_question, recovery_answer_salt, recovery_answer_hash) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (username_clean, name_clean, salt, saved_hash, question_clean, answer_salt, answer_hash),
            )
            user_id = _inserted_id(cursor)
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


def get_account_recovery_question(username: str) -> dict[str, Any] | None:
    value = str(username or "").strip().lower()
    if not value:
        return None
    with database_connection() as connection:
        row = connection.execute(
            "SELECT id, username, recovery_question FROM users WHERE username = ? AND recovery_question != ''",
            (value,),
        ).fetchone()
    if row is None:
        return None
    return {"id": int(row["id"]), "username": row["username"], "question": row["recovery_question"]}


def get_user_recovery_question(user_id: int) -> str:
    with database_connection() as connection:
        row = connection.execute("SELECT recovery_question FROM users WHERE id = ?", (user_id,)).fetchone()
    return str(row["recovery_question"] or "") if row else ""


def set_user_recovery_question(user_id: int, question: str, answer: str) -> str:
    question_clean, answer_salt, answer_hash = _prepare_recovery(question, answer)
    with database_connection() as connection:
        connection.execute(
            "UPDATE users SET recovery_question = ?, recovery_answer_salt = ?, recovery_answer_hash = ? WHERE id = ?",
            (question_clean, answer_salt, answer_hash, user_id),
        )
    return question_clean


def verify_recovery_answer(user_id: int, answer: str) -> bool:
    with database_connection() as connection:
        row = connection.execute(
            "SELECT recovery_answer_salt, recovery_answer_hash FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
    if row is None or not row["recovery_answer_salt"] or not row["recovery_answer_hash"]:
        return False
    return password_matches(_normalise_answer(answer), row["recovery_answer_salt"], row["recovery_answer_hash"])


def verify_user_password(user_id: int, password: str) -> bool:
    with database_connection() as connection:
        row = connection.execute(
            "SELECT password_salt, password_hash FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
    if row is None:
        return False
    return password_matches(password, row["password_salt"], row["password_hash"])


def invalidate_password_resets(user_id: int) -> None:
    now = datetime.now(UTC).isoformat()
    with database_connection() as connection:
        connection.execute(
            "UPDATE password_reset_tokens SET used_at = ? WHERE owner_user_id = ? AND used_at IS NULL",
            (now, user_id),
        )


def record_password_reset_failure(token: str, limit: int = 5) -> int:
    """Count a wrong recovery answer and invalidate the session at the limit."""
    now = datetime.now(UTC).isoformat()
    token_hash = hash_reset_token(token)
    with database_connection() as connection:
        row = connection.execute(
            "SELECT id, attempts FROM password_reset_tokens WHERE token_hash = ? AND used_at IS NULL AND expires_at > ?",
            (token_hash, now),
        ).fetchone()
        if row is None:
            return 0
        attempts = int(row["attempts"]) + 1
        if attempts >= limit:
            connection.execute(
                "UPDATE password_reset_tokens SET attempts = ?, used_at = ? WHERE id = ?",
                (attempts, now, row["id"]),
            )
            return 0
        connection.execute(
            "UPDATE password_reset_tokens SET attempts = ? WHERE id = ?",
            (attempts, row["id"]),
        )
        return limit - attempts


def get_password_reset_owner(token: str) -> int | None:
    """Return the account for a valid reset session without consuming it."""
    now = datetime.now(UTC).isoformat()
    with database_connection() as connection:
        row = connection.execute(
            "SELECT owner_user_id FROM password_reset_tokens WHERE token_hash = ? AND used_at IS NULL AND expires_at > ? AND attempts < 5",
            (hash_reset_token(token), now),
        ).fetchone()
    return int(row["owner_user_id"]) if row else None


def create_password_reset(user_id: int, token: str, expires_at: datetime) -> None:
    now = datetime.now(UTC).isoformat()
    with database_connection() as connection:
        connection.execute("DELETE FROM password_reset_tokens WHERE expires_at <= ?", (now,))
        # Only one active reset session per account; a newly requested question
        # invalidates any earlier token.
        connection.execute(
            "UPDATE password_reset_tokens SET used_at = ? WHERE owner_user_id = ? AND used_at IS NULL",
            (now, user_id),
        )
        connection.execute(
            "INSERT INTO password_reset_tokens (owner_user_id, token_hash, expires_at) VALUES (?, ?, ?)",
            (user_id, hash_reset_token(token), expires_at.isoformat()),
        )


def consume_password_reset(token: str) -> int | None:
    """Return the account id for a valid, unused token and consume it atomically."""
    token_hash = hash_reset_token(token)
    now = datetime.now(UTC).isoformat()
    with database_connection() as connection:
        row = connection.execute(
            """SELECT id, owner_user_id FROM password_reset_tokens
               WHERE token_hash = ? AND used_at IS NULL AND expires_at > ?""",
            (token_hash, now),
        ).fetchone()
        if row is None:
            return None
        updated = connection.execute(
            "UPDATE password_reset_tokens SET used_at = ? WHERE id = ? AND used_at IS NULL",
            (now, row["id"]),
        )
        if updated.rowcount != 1:
            return None
        return int(row["owner_user_id"])


def set_user_password(user_id: int, password: str) -> None:
    if len(password) < 12:
        raise ValueError("Choose a password with at least 12 characters.")
    salt, saved_hash = hash_password(password)
    with database_connection() as connection:
        connection.execute(
            "UPDATE users SET password_salt = ?, password_hash = ? WHERE id = ?",
            (salt, saved_hash, user_id),
        )
        # A password change invalidates every existing sign-in session.
        connection.execute("DELETE FROM auth_sessions WHERE owner_user_id = ?", (user_id,))


def create_auth_session(user_id: int, remember_me: bool = True) -> tuple[str, datetime]:
    token = create_session_token()
    expires = datetime.now(UTC) + timedelta(days=30 if remember_me else 1)
    with database_connection() as connection:
        connection.execute(
            "INSERT INTO auth_sessions (owner_user_id, token_hash, expires_at) VALUES (?, ?, ?)",
            (user_id, hash_session_token(token), expires.isoformat()),
        )
        connection.execute("DELETE FROM auth_sessions WHERE expires_at <= ?", (datetime.now(UTC).isoformat(),))
    return token, expires


def get_user_for_session(token: str | None) -> dict[str, Any] | None:
    if not token:
        return None
    token_hash = hash_session_token(token)
    now = datetime.now(UTC).isoformat()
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
        # Trusted row metadata must win over any values inside the encrypted payload.
        is_primary = bool(row["is_primary"])
        relationship = "You" if is_primary else str(details.get("relationship") or "Family member").strip()
        if not is_primary and relationship.casefold() == "you":
            relationship = "Family member"
        result.append({**details, "id": int(row["id"]), "is_primary": is_primary, "relationship": relationship})
    return result


def _validate_profile(member_name: str, age: int, city: str, state: str) -> None:
    if not member_name.strip() or not city.strip() or not state.strip():
        raise ValueError("Enter the family member's name, city, and state.")
    if not 1 <= int(age) <= 120:
        raise ValueError("Enter an age between 1 and 120.")


def add_family_profile(
    owner_user_id: int,
    member_name: str,
    age: int,
    city: str,
    state: str,
    medical_notes: str,
    relationship: str = "Family member",
    gender: str = "Prefer not to say",
) -> int:
    _validate_profile(member_name, age, city, state)
    relationship_clean = relationship.strip() or "Family member"
    if relationship_clean.casefold() == "you":
        raise ValueError("Only your primary profile can represent you. Choose a different relationship.")
    details = {
        "member_name": member_name.strip(),
        "relationship": relationship_clean,
        "age": int(age),
        "city": city.strip(),
        "state": state.strip(),
        "medical_notes": medical_notes.strip(),
        "gender": gender.strip() or "Prefer not to say",
    }
    encrypted = encrypt_profile_details(details)
    with database_connection() as connection:
        cursor = connection.execute(
            "INSERT INTO family_profiles (owner_user_id, member_name, encrypted_details, is_primary) VALUES (?, ?, ?, 0)",
            (owner_user_id, "Family member", encrypted),
        )
        return _inserted_id(cursor)


def update_family_profile(
    owner_user_id: int,
    profile_id: int,
    member_name: str,
    age: int,
    city: str,
    state: str,
    medical_notes: str,
    relationship: str = "Family member",
    gender: str = "Prefer not to say",
) -> bool:
    _validate_profile(member_name, age, city, state)
    relationship_clean = relationship.strip() or "Family member"
    with database_connection() as connection:
        row = connection.execute(
            "SELECT is_primary FROM family_profiles WHERE id = ? AND owner_user_id = ?",
            (profile_id, owner_user_id),
        ).fetchone()
        if row is None:
            return False
        if row["is_primary"]:
            relationship_clean = "You"
        elif relationship_clean.casefold() == "you":
            raise ValueError("Only your primary profile can represent you. Choose a different relationship.")
        details = {
            "member_name": member_name.strip(),
            "relationship": relationship_clean,
            "age": int(age),
            "city": city.strip(),
            "state": state.strip(),
            "medical_notes": medical_notes.strip(),
            "gender": gender.strip() or "Prefer not to say",
        }
        encrypted = encrypt_profile_details(details)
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
            (
                owner_user_id,
                location_name.strip(),
                location_type,
                pm25,
                pm10,
                device_aqi,
                source_label.strip() or "Manual reading",
                notes.strip(),
            ),
        )
        return _inserted_id(cursor)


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


def add_notification(
    owner_user_id: int,
    title: str,
    body: str,
    aqi: float | None = None,
    category: str = "",
    location_label: str = "",
    provider: str = "",
) -> int:
    if not title.strip() or not body.strip():
        raise ValueError("A notification needs a title and a message.")
    with database_connection() as connection:
        cursor = connection.execute(
            """INSERT INTO notifications
               (owner_user_id, title, body, aqi, category, location_label, provider)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                owner_user_id,
                title.strip(),
                body.strip(),
                aqi,
                category.strip(),
                location_label.strip(),
                provider.strip(),
            ),
        )
        return _inserted_id(cursor)


def get_notifications(owner_user_id: int, limit: int = 20) -> list[dict[str, Any]]:
    with database_connection() as connection:
        rows = connection.execute(
            """SELECT id, title, body, aqi, category, location_label, provider, is_read, created_at
               FROM notifications WHERE owner_user_id = ?
               ORDER BY created_at DESC, id DESC LIMIT ?""",
            (owner_user_id, max(1, min(limit, 100))),
        ).fetchall()
    return [{**dict(row), "is_read": bool(row["is_read"])} for row in rows]


def mark_notification_read(owner_user_id: int, notification_id: int) -> bool:
    with database_connection() as connection:
        cursor = connection.execute(
            "UPDATE notifications SET is_read = 1 WHERE id = ? AND owner_user_id = ?",
            (notification_id, owner_user_id),
        )
        return cursor.rowcount > 0


def mark_all_notifications_read(owner_user_id: int) -> int:
    with database_connection() as connection:
        cursor = connection.execute(
            "UPDATE notifications SET is_read = 1 WHERE owner_user_id = ? AND is_read = 0",
            (owner_user_id,),
        )
        return int(cursor.rowcount)
