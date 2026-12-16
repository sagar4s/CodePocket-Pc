"""Local SQLite persistence for chat history and inference settings."""

from __future__ import annotations

import os
import sqlite3
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional


def get_app_data_dir() -> Path:
    """Return %LOCALAPPDATA%/OfflineCoder on Windows or XDG fallback elsewhere."""
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        base = Path(local_app_data)
    else:
        base = Path.home() / ".local" / "share"
    app_dir = base / "OfflineCoder"
    app_dir.mkdir(parents=True, exist_ok=True)
    return app_dir


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class ChatSummary:
    id: str
    title: str
    model_name: str
    created_at: str
    updated_at: str


@dataclass
class ChatMessage:
    id: int
    chat_id: str
    role: str
    content: str
    created_at: str


class ChatDatabase:
    """Thread-safe SQLite storage for conversations and inference parameters."""

    DEFAULT_SETTINGS = {
        "max_length": "2048",
        "temperature": "0.2",
        "top_p": "0.95",
        "last_model": "",
    }

    def __init__(self, db_path: Optional[Path] = None) -> None:
        self.db_path = db_path or (get_app_data_dir() / "chats.db")
        self._lock = threading.Lock()
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def _init_schema(self) -> None:
        with self._lock:
            with self._connect() as conn:
                conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS chats (
                        id TEXT PRIMARY KEY,
                        title TEXT NOT NULL,
                        model_name TEXT NOT NULL DEFAULT '',
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    );

                    CREATE TABLE IF NOT EXISTS messages (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        chat_id TEXT NOT NULL,
                        role TEXT NOT NULL CHECK(role IN ('user', 'assistant', 'system')),
                        content TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        FOREIGN KEY (chat_id) REFERENCES chats(id) ON DELETE CASCADE
                    );

                    CREATE INDEX IF NOT EXISTS idx_messages_chat_id
                        ON messages(chat_id, id);

                    CREATE TABLE IF NOT EXISTS settings (
                        key TEXT PRIMARY KEY,
                        value TEXT NOT NULL
                    );
                    """
                )
                for key, value in self.DEFAULT_SETTINGS.items():
                    conn.execute(
                        "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?);",
                        (key, value),
                    )
                conn.commit()

    def create_chat(self, title: str = "New Chat", model_name: str = "") -> ChatSummary:
        chat_id = str(uuid.uuid4())
        now = _utc_now_iso()
        with self._lock:
            with self._connect() as conn:
                conn.execute(
                    """
                    INSERT INTO chats (id, title, model_name, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?);
                    """,
                    (chat_id, title, model_name, now, now),
                )
                conn.commit()
        return ChatSummary(
            id=chat_id,
            title=title,
            model_name=model_name,
            created_at=now,
            updated_at=now,
        )

    def list_chats(self) -> list[ChatSummary]:
        with self._lock:
            with self._connect() as conn:
                rows = conn.execute(
                    """
                    SELECT id, title, model_name, created_at, updated_at
                    FROM chats
                    ORDER BY updated_at DESC;
                    """
                ).fetchall()
        return [
            ChatSummary(
                id=row["id"],
                title=row["title"],
                model_name=row["model_name"],
                created_at=row["created_at"],
                updated_at=row["updated_at"],
            )
            for row in rows
        ]

    def get_chat_messages(self, chat_id: str) -> list[ChatMessage]:
        with self._lock:
            with self._connect() as conn:
                rows = conn.execute(
                    """
                    SELECT id, chat_id, role, content, created_at
                    FROM messages
                    WHERE chat_id = ?
                    ORDER BY id ASC;
                    """,
                    (chat_id,),
                ).fetchall()
        return [
            ChatMessage(
                id=row["id"],
                chat_id=row["chat_id"],
                role=row["role"],
                content=row["content"],
                created_at=row["created_at"],
            )
            for row in rows
        ]

    def add_message(self, chat_id: str, role: str, content: str) -> ChatMessage:
        now = _utc_now_iso()
        with self._lock:
            with self._connect() as conn:
                cur = conn.execute(
                    """
                    INSERT INTO messages (chat_id, role, content, created_at)
                    VALUES (?, ?, ?, ?);
                    """,
                    (chat_id, role, content, now),
                )
                conn.execute(
                    "UPDATE chats SET updated_at = ? WHERE id = ?;",
                    (now, chat_id),
                )
                conn.commit()
                msg_id = int(cur.lastrowid)
        return ChatMessage(
            id=msg_id,
            chat_id=chat_id,
            role=role,
            content=content,
            created_at=now,
        )

    def update_chat_title(self, chat_id: str, title: str) -> None:
        clean_title = title.strip().replace("\n", " ")[:60] or "New Chat"
        with self._lock:
            with self._connect() as conn:
                conn.execute(
                    "UPDATE chats SET title = ?, updated_at = ? WHERE id = ?;",
                    (clean_title, _utc_now_iso(), chat_id),
                )
                conn.commit()

    def update_chat_model(self, chat_id: str, model_name: str) -> None:
        with self._lock:
            with self._connect() as conn:
                conn.execute(
                    "UPDATE chats SET model_name = ? WHERE id = ?;",
                    (model_name, chat_id),
                )
                conn.commit()

    def delete_chat(self, chat_id: str) -> None:
        with self._lock:
            with self._connect() as conn:
                conn.execute("DELETE FROM chats WHERE id = ?;", (chat_id,))
                conn.commit()

    def get_settings(self) -> dict[str, str]:
        with self._lock:
            with self._connect() as conn:
                rows = conn.execute("SELECT key, value FROM settings;").fetchall()
        merged = dict(self.DEFAULT_SETTINGS)
        for row in rows:
            merged[row["key"]] = row["value"]
        return merged

    def save_setting(self, key: str, value: str) -> None:
        with self._lock:
            with self._connect() as conn:
                conn.execute(
                    """
                    INSERT INTO settings (key, value) VALUES (?, ?)
                    ON CONFLICT(key) DO UPDATE SET value = excluded.value;
                    """,
                    (key, str(value)),
                )
                conn.commit()
