# -*- coding: utf-8 -*-
"""
Quản lý cơ sở dữ liệu đa nền tảng cho ứng dụng web công khai:
- Khi triển khai trên Render / Public Web có biến môi trường DATABASE_URL (PostgreSQL từ Neon / Supabase / Render):
  tự động kết nối PostgreSQL lưu trữ bền vững, không bao giờ mất dữ liệu khi server nghỉ hoặc khởi động lại.
- Khi chạy cục bộ trên máy tính (không đặt DATABASE_URL):
  tự động dùng SQLite (nihongo_public.db) để chạy ngay không cần cài đặt thêm.
"""

import json
import os
import queue
import sqlite3
import time
from datetime import datetime, timedelta, timezone

_PG_POOL: "queue.LifoQueue" = queue.LifoQueue(maxsize=8)
_PG_PING_IDLE_SECONDS = 30.0

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(BASE_DIR, ".env.local"))
    load_dotenv(os.path.join(BASE_DIR, ".env"))
except ImportError:
    pass

from data.seed_data import SAMPLE_VOCAB, build_kana_items

DB_PATH = os.environ.get("DATABASE_PATH", os.path.join(BASE_DIR, "nihongo_public.db"))


def get_database_url() -> str:
    url = os.environ.get("DATABASE_URL", "").strip()
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    return url


def is_postgres() -> bool:
    url = get_database_url()
    return url.startswith("postgresql://") or url.startswith("postgresql+psycopg://")


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def utc_now_iso() -> str:
    return utc_now().strftime("%Y-%m-%dT%H:%M:%SZ")


def today_date_str() -> str:
    vn_now = utc_now() + timedelta(hours=7)
    return vn_now.strftime("%Y-%m-%d")


def yesterday_date_str() -> str:
    vn_yesterday = utc_now() + timedelta(hours=7) - timedelta(days=1)
    return vn_yesterday.strftime("%Y-%m-%d")


class DBConnection:
    """Lớp bọc đồng nhất giao diện truy vấn cho cả SQLite và PostgreSQL (hỗ trợ Connection Pool)."""

    def __init__(self, raw_conn, postgres: bool, pooled: bool = False):
        self._conn = raw_conn
        self.is_postgres = postgres
        self._pooled = pooled
        self._released = False

    def _adapt_sql(self, sql: str) -> str:
        if not self.is_postgres:
            return sql
        return sql.replace("?", "%s")

    def execute(self, sql: str, params=()):
        adapted = self._adapt_sql(sql)
        if self.is_postgres:
            cur = self._conn.cursor()
            cur.execute(adapted, tuple(params) if params else None)
            return cur
        return self._conn.execute(adapted, params)

    def executemany(self, sql: str, seq_of_params):
        adapted = self._adapt_sql(sql)
        if self.is_postgres:
            cur = self._conn.cursor()
            cur.executemany(adapted, seq_of_params)
            return cur
        return self._conn.executemany(adapted, seq_of_params)

    def commit(self) -> None:
        self._conn.commit()

    def rollback(self) -> None:
        self._conn.rollback()

    def close(self) -> None:
        if self._released:
            return
        self._released = True
        if self._pooled and self.is_postgres:
            try:
                if not self._conn.closed:
                    # Đưa kết nối sạch về pool kèm mốc thời gian để tránh round-trip thừa
                    self._conn.rollback()
                    _PG_POOL.put_nowait((self._conn, time.monotonic()))
                    return
            except Exception:
                pass
        try:
            self._conn.close()
        except Exception:
            pass

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if exc_type is None:
            self._conn.commit()
        else:
            self._conn.rollback()
        return False


def _open_fresh_pg_conn():
    import psycopg
    from psycopg.rows import dict_row

    db_url = get_database_url().replace("postgresql+psycopg://", "postgresql://")
    return psycopg.connect(db_url, row_factory=dict_row, connect_timeout=15)


def get_connection() -> DBConnection:
    if is_postgres():
        while True:
            try:
                raw, last_used = _PG_POOL.get_nowait()
            except queue.Empty:
                raw = _open_fresh_pg_conn()
                return DBConnection(raw, postgres=True, pooled=True)
            try:
                if not raw.closed:
                    if (time.monotonic() - last_used) > _PG_PING_IDLE_SECONDS:
                        raw.execute("SELECT 1")
                        raw.rollback()
                    return DBConnection(raw, postgres=True, pooled=True)
            except Exception:
                try:
                    raw.close()
                except Exception:
                    pass

    raw = sqlite3.connect(DB_PATH, timeout=15)
    raw.row_factory = sqlite3.Row
    raw.execute("PRAGMA foreign_keys = ON;")
    raw.execute("PRAGMA journal_mode = WAL;")
    return DBConnection(raw, postgres=False, pooled=False)


def _ensure_sqlite_user_columns(conn: DBConnection) -> None:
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
        ("role", "TEXT NOT NULL DEFAULT 'member'"),
        ("is_locked", "INTEGER NOT NULL DEFAULT 0"),
        ("email", "TEXT NOT NULL DEFAULT ''"),
    ]
    for col_name, col_def in needed:
        if col_name not in existing:
            conn.execute(f"ALTER TABLE users ADD COLUMN {col_name} {col_def}")

    vocab_cols = {
        row["name"] for row in conn.execute("PRAGMA table_info(public_vocab)").fetchall()
    }
    if "status" not in vocab_cols:
        conn.execute("ALTER TABLE public_vocab ADD COLUMN status TEXT NOT NULL DEFAULT 'approved'")


def _ensure_postgres_columns(conn: DBConnection) -> None:
    alter_stmts = [
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS role TEXT NOT NULL DEFAULT 'member'",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS is_locked INTEGER NOT NULL DEFAULT 0",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS email TEXT NOT NULL DEFAULT ''",
        "ALTER TABLE public_vocab ADD COLUMN IF NOT EXISTS status TEXT NOT NULL DEFAULT 'approved'",
    ]
    for stmt in alter_stmts:
        conn.execute(stmt)


def _create_tables(conn: DBConnection) -> None:
    id_pk = "SERIAL PRIMARY KEY" if conn.is_postgres else "INTEGER PRIMARY KEY AUTOINCREMENT"
    real_type = "DOUBLE PRECISION" if conn.is_postgres else "REAL"
    username_col = "TEXT NOT NULL UNIQUE" if conn.is_postgres else "TEXT NOT NULL UNIQUE COLLATE NOCASE"

    statements = [
        f"""
        CREATE TABLE IF NOT EXISTS users (
            id {id_pk},
            username {username_col},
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
        )
        """,
        """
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
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS public_vocab (
            id TEXT PRIMARY KEY,
            kana TEXT NOT NULL,
            kanji TEXT NOT NULL DEFAULT '',
            romaji TEXT NOT NULL,
            meaning TEXT NOT NULL,
            topic TEXT NOT NULL,
            example TEXT NOT NULL DEFAULT '',
            author_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
            author_name TEXT NOT NULL DEFAULT 'Hệ thống',
            is_seed INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS user_mastered (
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            item_id TEXT NOT NULL,
            created_at TEXT NOT NULL,
            PRIMARY KEY (user_id, item_id)
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS user_selected (
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            item_id TEXT NOT NULL,
            PRIMARY KEY (user_id, item_id)
        )
        """,
        f"""
        CREATE TABLE IF NOT EXISTS user_srs (
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            item_id TEXT NOT NULL,
            repetitions INTEGER NOT NULL DEFAULT 0,
            interval_days {real_type} NOT NULL DEFAULT 0,
            ease_factor {real_type} NOT NULL DEFAULT 2.5,
            next_review_at TEXT NOT NULL,
            last_grade INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT NOT NULL,
            PRIMARY KEY (user_id, item_id)
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS user_notebook (
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            item_id TEXT NOT NULL,
            note TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            PRIMARY KEY (user_id, item_id)
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS user_lessons (
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            lesson_id TEXT NOT NULL,
            completed_at TEXT NOT NULL,
            PRIMARY KEY (user_id, lesson_id)
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS user_study_days (
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            study_date TEXT NOT NULL,
            xp_earned INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY (user_id, study_date)
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS user_badges (
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            badge_code TEXT NOT NULL,
            earned_at TEXT NOT NULL,
            PRIMARY KEY (user_id, badge_code)
        )
        """,
        f"""
        CREATE TABLE IF NOT EXISTS quiz_attempts (
            id {id_pk},
            user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
            author_name TEXT NOT NULL,
            score INTEGER NOT NULL,
            total INTEGER NOT NULL,
            accuracy INTEGER NOT NULL,
            quiz_mode TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
        """,
        f"""
        CREATE TABLE IF NOT EXISTS content_reports (
            id {id_pk},
            code TEXT NOT NULL,
            target_type TEXT NOT NULL DEFAULT 'vocab',
            target_id TEXT NOT NULL DEFAULT '',
            target_title TEXT NOT NULL,
            excerpt TEXT NOT NULL DEFAULT '',
            reason TEXT NOT NULL,
            detail TEXT NOT NULL DEFAULT '',
            reporter_name TEXT NOT NULL DEFAULT 'Hệ thống',
            status TEXT NOT NULL DEFAULT 'open',
            resolved_by TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            resolved_at TEXT NOT NULL DEFAULT ''
        )
        """,
        f"""
        CREATE TABLE IF NOT EXISTS admin_logs (
            id {id_pk},
            actor_name TEXT NOT NULL,
            category TEXT NOT NULL,
            action_text TEXT NOT NULL,
            status_label TEXT NOT NULL DEFAULT 'Hoàn tất',
            http_code INTEGER NOT NULL DEFAULT 200,
            created_at TEXT NOT NULL
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS custom_lessons (
            id TEXT PRIMARY KEY,
            level INTEGER NOT NULL DEFAULT 1,
            order_no INTEGER NOT NULL DEFAULT 1,
            title TEXT NOT NULL,
            subtitle TEXT NOT NULL DEFAULT '',
            grammar_note TEXT NOT NULL DEFAULT '',
            sample_jp TEXT NOT NULL DEFAULT '',
            xp_reward INTEGER NOT NULL DEFAULT 20,
            status TEXT NOT NULL DEFAULT 'active',
            updated_at TEXT NOT NULL
        )
        """,
    ]

    for stmt in statements:
        conn.execute(stmt)

    if conn.is_postgres:
        conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_users_username_lower ON users (LOWER(username))"
        )
        _ensure_postgres_columns(conn)
    else:
        _ensure_sqlite_user_columns(conn)

    # Index tối ưu tốc độ lọc từ vựng, bảng xếp hạng và thống kê SRS
    index_stmts = [
        "CREATE INDEX IF NOT EXISTS idx_public_vocab_status_topic ON public_vocab (status, topic)",
        "CREATE INDEX IF NOT EXISTS idx_public_vocab_seed_created ON public_vocab (is_seed, created_at)",
        "CREATE INDEX IF NOT EXISTS idx_users_xp ON users (xp DESC)",
        "CREATE INDEX IF NOT EXISTS idx_user_srs_uid ON user_srs (user_id)",
        "CREATE INDEX IF NOT EXISTS idx_user_study_days_date ON user_study_days (study_date)",
        "CREATE INDEX IF NOT EXISTS idx_quiz_attempts_created ON quiz_attempts (created_at)",
    ]
    for idx_sql in index_stmts:
        conn.execute(idx_sql)


def init_db() -> None:
    conn = get_connection()
    try:
        with conn:
            _create_tables(conn)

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
                    ON CONFLICT DO NOTHING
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
                        author_id, author_name, is_seed, status, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, NULL, 'Hệ thống', 1, 'approved', ?)
                    ON CONFLICT DO NOTHING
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

            # Đảm bảo luôn có ít nhất 1 tài khoản quản trị mặc định (admin / admin123 hoặc theo biến môi trường)
            admin_cnt = conn.execute(
                "SELECT COUNT(*) AS cnt FROM users WHERE role = 'admin'"
            ).fetchone()["cnt"]
            if admin_cnt == 0:
                from werkzeug.security import generate_password_hash

                admin_user = os.environ.get("ADMIN_USERNAME", "admin").strip().lower() or "admin"
                admin_pass = os.environ.get("ADMIN_PASSWORD", "admin123")
                existing_admin = conn.execute(
                    "SELECT id FROM users WHERE LOWER(username) = ?", (admin_user,)
                ).fetchone()
                if existing_admin:
                    conn.execute(
                        "UPDATE users SET role = 'admin', is_locked = 0 WHERE id = ?",
                        (existing_admin["id"],),
                    )
                else:
                    now = utc_now_iso()
                    conn.execute(
                        """
                        INSERT INTO users (
                            username, display_name, password_hash, created_at,
                            role, is_locked, email
                        ) VALUES (?, ?, ?, ?, 'admin', 0, ?)
                        """,
                        (
                            admin_user,
                            "Quản trị viên",
                            generate_password_hash(admin_pass),
                            now,
                            f"{admin_user}@nihongo.local",
                        ),
                    )

            # Dữ liệu mẫu ban đầu cho Báo cáo & Nhật ký nếu bảng đang trống
            report_cnt = conn.execute("SELECT COUNT(*) AS cnt FROM content_reports").fetchone()["cnt"]
            if report_cnt == 0:
                now = utc_now_iso()
                sample_reports = [
                    (
                        "BC-104",
                        "vocab",
                        "v_01",
                        "Từ vựng · あめ",
                        "あめ · nghĩa đang hiển thị: nước",
                        "Sai nghĩa",
                        'Người dùng báo mục từ ghi "nước" thay vì "mưa / kẹo".',
                        "Hệ thống kiểm duyệt",
                        "open",
                        "",
                        now,
                        "",
                    ),
                    (
                        "BC-103",
                        "lesson",
                        "lesson_3",
                        "Bình luận · Bài 03",
                        '"Đăng ký khoá học tại đường dẫn..."',
                        "Spam",
                        "Cùng một nội dung quảng cáo được lặp lại dưới ba bài học.",
                        "Hệ thống kiểm duyệt",
                        "open",
                        "",
                        now,
                        "",
                    ),
                    (
                        "BC-102",
                        "vocab",
                        "v_02",
                        "Từ vựng · きって",
                        "きって · ví dụ được báo: ここにきて。",
                        "Ví dụ không khớp",
                        "Câu ví dụ dùng きて (đến đây) thay cho きって (tem thư).",
                        "Hệ thống kiểm duyệt",
                        "open",
                        "",
                        now,
                        "",
                    ),
                ]
                conn.executemany(
                    """
                    INSERT INTO content_reports (
                        code, target_type, target_id, target_title, excerpt,
                        reason, detail, reporter_name, status, resolved_by,
                        created_at, resolved_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    sample_reports,
                )

            log_cnt = conn.execute("SELECT COUNT(*) AS cnt FROM admin_logs").fetchone()["cnt"]
            if log_cnt == 0:
                now = utc_now_iso()
                db_label = "Neon PostgreSQL" if conn.is_postgres else "SQLite"
                conn.executemany(
                    """
                    INSERT INTO admin_logs (actor_name, category, action_text, status_label, http_code, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    [
                        ("Hệ thống", "Hệ thống", f"Đồng bộ {db_label}", "Hoàn tất", 200, now),
                        ("Hệ thống", "Hệ thống", "Kiểm tra Seed mẫu (208 Kana)", "Hoàn tất", 200, now),
                    ],
                )
    finally:
        conn.close()
