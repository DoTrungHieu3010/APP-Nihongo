# -*- coding: utf-8 -*-
"""
Quản lý cơ sở dữ liệu SQLite cho ứng dụng web học tiếng Nhật công khai:
- Tài khoản người dùng (XP, chuỗi ngày học Streak, cài đặt nhắc nhở, kỹ năng)
- Bảng chữ cái Hiragana & Katakana (208 mục) + Kho từ vựng lưu công khai
- Lặp lại ngắt quãng SRS (user_srs) & Sổ tay từ vựng cá nhân (user_notebook)
- Tiến độ Bài học theo cấp độ (user_lessons), Lịch sử ngày học (user_study_days)
- Huy hiệu thành tích (user_badges) & Lịch sử kiểm tra / Bảng xếp hạng công khai
"""

import json
import os
import sqlite3
from datetime import datetime, timedelta, timezone

from seed_data import SAMPLE_VOCAB, build_kana_items

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("DATABASE_PATH", os.path.join(BASE_DIR, "nihongo_public.db"))


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def utc_now_iso() -> str:
    return utc_now().strftime("%Y-%m-%dT%H:%M:%SZ")


def today_date_str() -> str:
    # Múi giờ Việt Nam UTC+7 để tính chuỗi ngày học chính xác cho người học
    vn_now = utc_now() + timedelta(hours=7)
    return vn_now.strftime("%Y-%m-%d")


def yesterday_date_str() -> str:
    vn_yesterday = utc_now() + timedelta(hours=7) - timedelta(days=1)
    return vn_yesterday.strftime("%Y-%m-%d")


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    return conn


def _ensure_user_columns(conn: sqlite3.Connection) -> None:
    existing = {
        row["name"] for row in conn.execute("PRAGMA table_info(users)").fetchall()
    }
    needed = [
        ("xp", "INTEGER NOT NULL DEFAULT 0"),
        ("current_streak", "INTEGER NOT NULL DEFAULT 0"),
        ("longest_streak", "INTEGER NOT NULL DEFAULT 0"),
        ("last_study_date", "TEXT NOT NULL DEFAULT ''"),
        ("reminder_time", "TEXT NOT NULL DEFAULT '20:00'"),
        ("reminder_enabled", "INTEGER NOT NULL DEFAULT 0"),
        ("srs_reviews_count", "INTEGER NOT NULL DEFAULT 0"),
        ("skills_mask", "TEXT NOT NULL DEFAULT ''"),
    ]
    for col_name, col_def in needed:
        if col_name not in existing:
            conn.execute(f"ALTER TABLE users ADD COLUMN {col_name} {col_def}")


def init_db() -> None:
    conn = get_connection()
    try:
        with conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    display_name TEXT NOT NULL,
                    password_hash TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    xp INTEGER NOT NULL DEFAULT 0,
                    current_streak INTEGER NOT NULL DEFAULT 0,
                    longest_streak INTEGER NOT NULL DEFAULT 0,
                    last_study_date TEXT NOT NULL DEFAULT '',
                    reminder_time TEXT NOT NULL DEFAULT '20:00',
                    reminder_enabled INTEGER NOT NULL DEFAULT 0,
                    srs_reviews_count INTEGER NOT NULL DEFAULT 0,
                    skills_mask TEXT NOT NULL DEFAULT ''
                );

                CREATE TABLE IF NOT EXISTS kana_items (
                    id TEXT PRIMARY KEY,
                    script TEXT NOT NULL,
                    category TEXT NOT NULL,
                    row_key TEXT NOT NULL,
                    group_label TEXT NOT NULL,
                    group_desc TEXT NOT NULL,
                    char_text TEXT NOT NULL,
                    pair_char TEXT NOT NULL,
                    romaji TEXT NOT NULL,
                    accepted_romaji_json TEXT NOT NULL,
                    slot INTEGER NOT NULL,
                    example_jp TEXT NOT NULL,
                    example_romaji TEXT NOT NULL,
                    example_vi TEXT NOT NULL,
                    sort_order INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS public_vocab (
                    id TEXT PRIMARY KEY,
                    kana TEXT NOT NULL,
                    kanji TEXT NOT NULL DEFAULT '',
                    romaji TEXT NOT NULL,
                    meaning TEXT NOT NULL,
                    topic TEXT NOT NULL,
                    example TEXT NOT NULL DEFAULT '',
                    author_id INTEGER,
                    author_name TEXT NOT NULL DEFAULT 'Hệ thống',
                    is_seed INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (author_id) REFERENCES users(id) ON DELETE SET NULL
                );

                CREATE TABLE IF NOT EXISTS user_mastered (
                    user_id INTEGER NOT NULL,
                    item_id TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    PRIMARY KEY (user_id, item_id),
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS user_selected (
                    user_id INTEGER NOT NULL,
                    item_id TEXT NOT NULL,
                    PRIMARY KEY (user_id, item_id),
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS user_srs (
                    user_id INTEGER NOT NULL,
                    item_id TEXT NOT NULL,
                    repetitions INTEGER NOT NULL DEFAULT 0,
                    interval_days REAL NOT NULL DEFAULT 0,
                    ease_factor REAL NOT NULL DEFAULT 2.5,
                    next_review_at TEXT NOT NULL,
                    last_grade INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (user_id, item_id),
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS user_notebook (
                    user_id INTEGER NOT NULL,
                    item_id TEXT NOT NULL,
                    note TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    PRIMARY KEY (user_id, item_id),
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS user_lessons (
                    user_id INTEGER NOT NULL,
                    lesson_id TEXT NOT NULL,
                    completed_at TEXT NOT NULL,
                    PRIMARY KEY (user_id, lesson_id),
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS user_study_days (
                    user_id INTEGER NOT NULL,
                    study_date TEXT NOT NULL,
                    xp_earned INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (user_id, study_date),
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS user_badges (
                    user_id INTEGER NOT NULL,
                    badge_code TEXT NOT NULL,
                    earned_at TEXT NOT NULL,
                    PRIMARY KEY (user_id, badge_code),
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS quiz_attempts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER,
                    author_name TEXT NOT NULL,
                    score INTEGER NOT NULL,
                    total INTEGER NOT NULL,
                    accuracy INTEGER NOT NULL,
                    quiz_mode TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
                );
                """
            )

            _ensure_user_columns(conn)

            kana_count = conn.execute("SELECT COUNT(*) AS cnt FROM kana_items").fetchone()["cnt"]
            if kana_count == 0:
                kana_rows = build_kana_items()
                conn.executemany(
                    """
                    INSERT INTO kana_items (
                        id, script, category, row_key, group_label, group_desc,
                        char_text, pair_char, romaji, accepted_romaji_json, slot,
                        example_jp, example_romaji, example_vi, sort_order
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            item["id"],
                            item["script"],
                            item["category"],
                            item["rowKey"],
                            item["groupLabel"],
                            item["groupDesc"],
                            item["char"],
                            item["pairChar"],
                            item["romaji"],
                            json.dumps(item["acceptedRomaji"], ensure_ascii=False),
                            item["slot"],
                            item["exampleJp"],
                            item["exampleRomaji"],
                            item["exampleVi"],
                            item["sortOrder"],
                        )
                        for item in kana_rows
                    ],
                )

            vocab_count = conn.execute("SELECT COUNT(*) AS cnt FROM public_vocab").fetchone()["cnt"]
            if vocab_count == 0:
                now = utc_now_iso()
                conn.executemany(
                    """
                    INSERT INTO public_vocab (
                        id, kana, kanji, romaji, meaning, topic, example,
                        author_id, author_name, is_seed, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, NULL, 'Hệ thống', 1, ?)
                    """,
                    [
                        (
                            v["code"],
                            v["kana"],
                            v["kanji"],
                            v["romaji"],
                            v["meaning"],
                            v["topic"],
                            v["example"],
                            now,
                        )
                        for v in SAMPLE_VOCAB
                    ],
                )
    finally:
        conn.close()
