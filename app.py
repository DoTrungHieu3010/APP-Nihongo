# -*- coding: utf-8 -*-
"""
Máy chủ Python Flask cho ứng dụng học Tiếng Nhật toàn diện (NihonGo).
Đáp ứng đầy đủ các nhóm chức năng:
- Tài khoản: Đăng ký, Đăng nhập, đồng bộ tiến độ
- Học tập: Bài học theo cấp độ, Bài tập tương tác (Trắc nghiệm, Điền từ, Ghép cặp, Nghe), 4 kỹ năng
- Ôn tập: Sổ tay từ vựng & Flashcard lặp lại ngắt quãng (SRS - SM-2)
- Động lực: Chuỗi ngày học (Streak), mục tiêu XP hàng ngày & cài đặt nhắc học
- Mở rộng: Bảng xếp hạng công khai, Huy hiệu, Giải thích ngữ pháp, Chế độ Offline (Service Worker + Sync)
"""

import csv
import gzip
import io
import json
import os
import re
import secrets
import time
import uuid
from datetime import timedelta
from functools import wraps

from flask import Flask, Response, jsonify, render_template, request, send_from_directory, session
from werkzeug.security import check_password_hash, generate_password_hash

from curriculum_data import (
    BADGE_DEFINITIONS,
    GRAMMAR_FILL_EXERCISES,
    KANA_NOTES,
    LESSONS_BY_LEVEL,
    SPEAKING_PRACTICE_ITEMS,
)
from database import (
    BASE_DIR,
    DB_PATH,
    get_connection,
    init_db,
    is_postgres,
    today_date_str,
    utc_now,
    utc_now_iso,
    yesterday_date_str,
)
from seed_data import KANA_CATEGORIES, KANA_ROWS, SAMPLE_VOCAB, build_kana_items

USERNAME_RE = re.compile(r"^[a-zA-Z0-9_]{3,30}$")
VALID_SKILLS = {"listening", "speaking", "reading", "writing"}


def _load_or_create_secret_key() -> str:
    env_key = os.environ.get("SECRET_KEY")
    if env_key:
        return env_key
    secret_file = os.path.join(BASE_DIR, ".flask_secret")
    if os.path.exists(secret_file):
        with open(secret_file, "r", encoding="utf-8") as f:
            val = f.read().strip()
            if val:
                return val
    generated = secrets.token_hex(32)
    try:
        with open(secret_file, "w", encoding="utf-8") as f:
            f.write(generated)
    except OSError:
        pass
    return generated


def compute_sm2_schedule(prev_reps: int, prev_interval: float, prev_ease: float, grade: int):
    """
    Tính lịch ôn tập lặp lại ngắt quãng (SRS):
    grade 0: Quên -> ôn lại sau 10 phút
    grade 1: Khó -> 1 ngày
    grade 2: Tốt -> 1 ngày -> 3 ngày -> interval * ease
    grade 3: Dễ -> 4 ngày -> interval * ease * 1.3
    """
    now = utc_now()
    ease = max(1.3, float(prev_ease or 2.5))
    reps = int(prev_reps or 0)
    interval = float(prev_interval or 0.0)

    if grade <= 0:
        reps = 0
        interval = 0.0
        ease = max(1.3, ease - 0.2)
        next_dt = now + timedelta(minutes=10)
    elif grade == 1:
        reps = max(1, reps)
        interval = 1.0 if interval < 1.0 else round(max(1.0, interval * 1.2), 1)
        ease = max(1.3, ease - 0.15)
        next_dt = now + timedelta(days=interval)
    elif grade == 2:
        reps += 1
        if reps == 1:
            interval = 1.0
        elif reps == 2:
            interval = 3.0
        else:
            interval = round(max(3.0, interval * ease), 1)
        next_dt = now + timedelta(days=interval)
    else:
        reps += 1
        if reps == 1:
            interval = 4.0
        else:
            interval = round(max(4.0, (interval or 2.0) * ease * 1.3), 1)
        ease = min(3.2, ease + 0.15)
        next_dt = now + timedelta(days=interval)

    return reps, interval, round(ease, 2), next_dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def create_app() -> Flask:
    init_db()

    application = Flask(__name__, template_folder="templates", static_folder="static")
    application.secret_key = _load_or_create_secret_key()
    application.config.update(
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        JSON_AS_ASCII=False,
    )

    # Bộ nhớ đệm nhẹ trong RAM (TTL) giảm truy vấn lặp lên Neon PostgreSQL
    _mem_cache = {}

    def cache_get(key: str, ttl: float):
        entry = _mem_cache.get(key)
        if not entry:
            return None
        val, ts = entry
        if ttl > 0 and (time.monotonic() - ts) > ttl:
            return None
        return val

    def cache_set(key: str, val):
        _mem_cache[key] = (val, time.monotonic())
        return val

    def invalidate_vocab_cache():
        for k in ("vocab_topics", "vocab_core", "community_stats", "total_vocab_count"):
            _mem_cache.pop(k, None)

    @application.after_request
    def compress_and_cache_response(response):
        # Cache header cho tài nguyên tĩnh có version (?v=...)
        if request.path.startswith("/static/") and request.args.get("v"):
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"

        # Nén Gzip tự động cho JSON / HTML / CSS / JS > 1KB
        if (
            response.status_code < 200
            or response.status_code >= 300
            or response.direct_passthrough
            or "Content-Encoding" in response.headers
            or "gzip" not in request.headers.get("Accept-Encoding", "").lower()
        ):
            return response

        ctype = response.content_type or ""
        if not any(t in ctype for t in ("application/json", "text/html", "text/css", "javascript")):
            return response

        raw_data = response.get_data()
        if len(raw_data) < 1024:
            return response

        compressed = gzip.compress(raw_data, compresslevel=5)
        response.set_data(compressed)
        response.headers["Content-Encoding"] = "gzip"
        response.headers["Content-Length"] = str(len(compressed))
        vary = response.headers.get("Vary", "")
        if "Accept-Encoding" not in vary:
            response.headers["Vary"] = f"{vary}, Accept-Encoding".strip(", ")
        return response

    def serialize_user_row(row) -> dict:
        today = today_date_str()
        yesterday = yesterday_date_str()
        last_date = row["last_study_date"] or ""
        streak = row["current_streak"] or 0
        if last_date and last_date not in (today, yesterday):
            streak = 0
        skills = [s for s in (row["skills_mask"] or "").split(",") if s in VALID_SKILLS]
        return {
            "id": row["id"],
            "username": row["username"],
            "displayName": row["display_name"],
            "email": row["email"] if "email" in row.keys() else "",
            "role": row["role"] if "role" in row.keys() and row["role"] else "member",
            "isLocked": bool(row["is_locked"]) if "is_locked" in row.keys() else False,
            "createdAt": row["created_at"],
            "xp": row["xp"] or 0,
            "currentStreak": streak,
            "longestStreak": row["longest_streak"] or 0,
            "lastStudyDate": last_date,
            "reminderTime": row["reminder_time"] or "20:00",
            "reminderEnabled": bool(row["reminder_enabled"]),
            "srsReviewsCount": row["srs_reviews_count"] or 0,
            "skillsPracticed": skills,
        }

    def get_current_user(conn):
        uid = session.get("user_id")
        if not uid:
            return None
        row = conn.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
        if not row:
            session.pop("user_id", None)
            return None
        user_obj = serialize_user_row(row)
        if user_obj["isLocked"]:
            session.pop("user_id", None)
            return None
        return user_obj

    def login_required(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            conn = get_connection()
            try:
                user = get_current_user(conn)
            finally:
                conn.close()
            if not user:
                return jsonify({"error": "Vui lòng đăng nhập để thực hiện thao tác này."}), 401
            return fn(*args, **kwargs)

        return wrapper

    def admin_required(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            conn = get_connection()
            try:
                user = get_current_user(conn)
            finally:
                conn.close()
            if not user:
                return jsonify({"error": "Vui lòng đăng nhập bằng tài khoản quản trị."}), 401
            if user.get("role") != "admin":
                return jsonify({"error": "Bạn không có quyền truy cập trang quản trị."}), 403
            return fn(*args, **kwargs)

        return wrapper

    def log_admin_action(
        conn,
        actor_name: str,
        category: str,
        action_text: str,
        status_label: str = "Hoàn tất",
        http_code: int = 200,
    ) -> None:
        conn.execute(
            """
            INSERT INTO admin_logs (actor_name, category, action_text, status_label, http_code, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (actor_name, category, action_text, status_label, http_code, utc_now_iso()),
        )

    def record_study_activity(conn, user_id: int, xp_gain: int = 0) -> None:
        """Cập nhật điểm XP, lịch sử học trong ngày và chuỗi ngày học liên tiếp (Streak)."""
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if not row:
            return

        today = today_date_str()
        yesterday = yesterday_date_str()
        last_date = row["last_study_date"] or ""
        cur_streak = row["current_streak"] or 0
        best_streak = row["longest_streak"] or 0

        if last_date == today:
            new_streak = max(1, cur_streak)
        elif last_date == yesterday:
            new_streak = cur_streak + 1
        else:
            new_streak = 1

        if new_streak > best_streak:
            best_streak = new_streak

        new_xp = max(0, (row["xp"] or 0) + max(0, xp_gain))
        conn.execute(
            """
            UPDATE users
            SET xp = ?, current_streak = ?, longest_streak = ?, last_study_date = ?
            WHERE id = ?
            """,
            (new_xp, new_streak, best_streak, today, user_id),
        )

        day_row = conn.execute(
            "SELECT xp_earned FROM user_study_days WHERE user_id = ? AND study_date = ?",
            (user_id, today),
        ).fetchone()
        if day_row:
            conn.execute(
                "UPDATE user_study_days SET xp_earned = xp_earned + ? WHERE user_id = ? AND study_date = ?",
                (max(0, xp_gain), user_id, today),
            )
        else:
            conn.execute(
                "INSERT INTO user_study_days (user_id, study_date, xp_earned) VALUES (?, ?, ?)",
                (user_id, today, max(0, xp_gain)),
            )

    def evaluate_and_award_badges(conn, user_id: int, extra_Trigger: str = "") -> list:
        """Kiểm tra điều kiện mở khoá huy hiệu mới và trả về danh sách mã huy hiệu vừa đạt."""
        existing = {
            r["badge_code"]
            for r in conn.execute(
                "SELECT badge_code FROM user_badges WHERE user_id = ?", (user_id,)
            ).fetchall()
        }
        user_row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if not user_row:
            return []

        mastered_all = conn.execute(
            "SELECT item_id FROM user_mastered WHERE user_id = ?", (user_id,)
        ).fetchall()
        mastered_ids = [r["item_id"] for r in mastered_all]
        kana_mastered = sum(
            1 for iid in mastered_ids if iid.startswith("hira_") or iid.startswith("kata_")
        )
        contrib_cnt = conn.execute(
            "SELECT COUNT(*) AS cnt FROM public_vocab WHERE author_id = ? AND is_seed = 0",
            (user_id,),
        ).fetchone()["cnt"]
        lesson_cnt = conn.execute(
            "SELECT COUNT(*) AS cnt FROM user_lessons WHERE user_id = ?", (user_id,)
        ).fetchone()["cnt"]
        skills = {s for s in (user_row["skills_mask"] or "").split(",") if s in VALID_SKILLS}

        candidates = []
        if len(mastered_ids) >= 10:
            candidates.append("first_10_mastered")
        if kana_mastered >= 46:
            candidates.append("kana_master_46")
        if contrib_cnt >= 1:
            candidates.append("community_contributor")
        if extra_Trigger == "perfect_quiz_10":
            candidates.append("perfect_quiz_10")
        if (user_row["srs_reviews_count"] or 0) >= 10:
            candidates.append("srs_reviewer_10")
        if (user_row["longest_streak"] or 0) >= 3 or (user_row["current_streak"] or 0) >= 3:
            candidates.append("streak_3_days")
        if len(skills) >= 4:
            candidates.append("four_skills_explorer")
        if lesson_cnt >= 1:
            candidates.append("level_completer")

        newly_awarded = []
        now = utc_now_iso()
        for code in candidates:
            if code not in existing:
                conn.execute(
                    "INSERT INTO user_badges (user_id, badge_code, earned_at) VALUES (?, ?, ?) ON CONFLICT DO NOTHING",
                    (user_id, code, now),
                )
                newly_awarded.append(code)
                existing.add(code)
        return newly_awarded

    def serialize_vocab_row(row) -> dict:
        return {
            "id": row["id"],
            "type": "vocab",
            "kana": row["kana"],
            "kanji": row["kanji"] or "",
            "romaji": row["romaji"],
            "meaning": row["meaning"],
            "topic": row["topic"],
            "groupLabel": row["topic"],
            "example": row["example"] or "",
            "authorId": row["author_id"],
            "authorName": row["author_name"] or "Hệ thống",
            "isSeed": bool(row["is_seed"]),
            "status": row["status"] if "status" in row.keys() and row["status"] else "approved",
            "createdAt": row["created_at"],
        }

    def fetch_vocab_topics(conn) -> tuple:
        cached = cache_get("vocab_topics", 120.0)
        if cached is not None:
            return cached
        rows = conn.execute(
            """
            SELECT topic, COUNT(*) AS cnt
            FROM public_vocab
            WHERE status = 'approved'
            GROUP BY topic
            """
        ).fetchall()
        total = sum(r["cnt"] for r in rows)
        jlpt_order = ["JLPT N5", "JLPT N4", "JLPT N3", "JLPT N2", "JLPT N1"]
        topics = sorted(
            [{"topic": r["topic"], "count": r["cnt"]} for r in rows],
            key=lambda x: (
                0 if x["topic"] in jlpt_order else 1,
                jlpt_order.index(x["topic"]) if x["topic"] in jlpt_order else 0,
                x["topic"],
            ),
        )
        return cache_set("vocab_topics", (topics, total))

    def fetch_core_public_vocab(conn, extra_ids=None) -> list:
        """Trả về bộ từ cốt lõi (~120 từ) + các từ user đang chọn/lưu để /api/bootstrap phản hồi siêu nhanh."""
        core = cache_get("vocab_core", 120.0)
        if core is None:
            rows = conn.execute(
                """
                SELECT id, kana, kanji, romaji, meaning, topic, example,
                       author_id, author_name, is_seed, status, created_at
                FROM public_vocab
                WHERE status = 'approved' AND (is_seed = 0 OR id NOT LIKE 'jlpt_%')
                ORDER BY is_seed ASC, created_at DESC, id ASC
                LIMIT 120
                """
            ).fetchall()
            core = [serialize_vocab_row(r) for r in rows]
            if len(core) < 100:
                extra_n5 = conn.execute(
                    """
                    SELECT id, kana, kanji, romaji, meaning, topic, example,
                           author_id, author_name, is_seed, status, created_at
                    FROM public_vocab
                    WHERE status = 'approved' AND topic = 'JLPT N5'
                    ORDER BY id ASC
                    LIMIT 40
                    """
                ).fetchall()
                existing_ids = {v["id"] for v in core}
                for r in extra_n5:
                    if r["id"] not in existing_ids:
                        core.append(serialize_vocab_row(r))
            cache_set("vocab_core", core)

        if not extra_ids:
            return list(core)

        existing_ids = {v["id"] for v in core}
        missing = [iid for iid in extra_ids if iid and iid not in existing_ids and not iid.startswith(("hira_", "kata_"))][:300]
        if not missing:
            return list(core)

        placeholders = ",".join(["?"] * len(missing))
        extra_rows = conn.execute(
            f"""
            SELECT id, kana, kanji, romaji, meaning, topic, example,
                   author_id, author_name, is_seed, status, created_at
            FROM public_vocab
            WHERE status = 'approved' AND id IN ({placeholders})
            """,
            tuple(missing),
        ).fetchall()
        return list(core) + [serialize_vocab_row(r) for r in extra_rows]

    def fetch_public_vocab(conn) -> list:
        return fetch_core_public_vocab(conn)

    def fetch_kana_items(conn) -> list:
        cached = cache_get("kana_items", 0)
        if cached is not None:
            return cached
        rows = conn.execute(
            """
            SELECT id, script, category, row_key, group_label, group_desc,
                   char_text, pair_char, romaji, accepted_romaji_json, slot,
                   example_jp, example_romaji, example_vi
            FROM kana_items
            ORDER BY sort_order ASC
            """
        ).fetchall()
        result = [
            {
                "id": r["id"],
                "type": "kana",
                "script": r["script"],
                "category": r["category"],
                "rowKey": r["row_key"],
                "groupLabel": r["group_label"],
                "groupDesc": r["group_desc"],
                "char": r["char_text"],
                "pairChar": r["pair_char"],
                "romaji": r["romaji"],
                "acceptedRomaji": json.loads(r["accepted_romaji_json"]),
                "slot": r["slot"],
                "exampleJp": r["example_jp"],
                "exampleRomaji": r["example_romaji"],
                "exampleVi": r["example_vi"],
                "note": KANA_NOTES.get(r["char_text"], ""),
            }
            for r in rows
        ]
        return cache_set("kana_items", result)

    def fetch_full_user_bundle(conn, user_id: int) -> dict:
        user_row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        mastered_ids = [
            r["item_id"]
            for r in conn.execute(
                "SELECT item_id FROM user_mastered WHERE user_id = ?", (user_id,)
            ).fetchall()
        ]
        s_rows = conn.execute(
            "SELECT item_id FROM user_selected WHERE user_id = ?", (user_id,)
        ).fetchall()
        selected_ids = [r["item_id"] for r in s_rows] if s_rows else None

        srs_rows = conn.execute(
            """
            SELECT item_id, repetitions, interval_days, ease_factor, next_review_at, last_grade, updated_at
            FROM user_srs WHERE user_id = ?
            """,
            (user_id,),
        ).fetchall()
        srs_map = {
            r["item_id"]: {
                "itemId": r["item_id"],
                "repetitions": r["repetitions"],
                "intervalDays": r["interval_days"],
                "easeFactor": r["ease_factor"],
                "nextReviewAt": r["next_review_at"],
                "lastGrade": r["last_grade"],
                "updatedAt": r["updated_at"],
            }
            for r in srs_rows
        }

        nb_rows = conn.execute(
            "SELECT item_id, note, created_at FROM user_notebook WHERE user_id = ? ORDER BY created_at DESC",
            (user_id,),
        ).fetchall()
        notebook = [
            {"itemId": r["item_id"], "note": r["note"], "createdAt": r["created_at"]}
            for r in nb_rows
        ]

        completed_lessons = [
            r["lesson_id"]
            for r in conn.execute(
                "SELECT lesson_id FROM user_lessons WHERE user_id = ?", (user_id,)
            ).fetchall()
        ]

        earned_badges = [
            {"code": r["badge_code"], "earnedAt": r["earned_at"]}
            for r in conn.execute(
                "SELECT badge_code, earned_at FROM user_badges WHERE user_id = ? ORDER BY earned_at DESC",
                (user_id,),
            ).fetchall()
        ]

        day_rows = conn.execute(
            "SELECT study_date, xp_earned FROM user_study_days WHERE user_id = ? ORDER BY study_date DESC LIMIT 14",
            (user_id,),
        ).fetchall()
        study_days = {r["study_date"]: r["xp_earned"] for r in day_rows}

        return {
            "user": serialize_user_row(user_row) if user_row else None,
            "masteredIds": mastered_ids,
            "selectedIds": selected_ids,
            "srsMap": srs_map,
            "notebook": notebook,
            "completedLessons": completed_lessons,
            "earnedBadges": earned_badges,
            "studyDays": study_days,
        }

    def fetch_public_leaderboard(conn) -> list:
        cached = cache_get("leaderboard", 30.0)
        if cached is not None:
            return cached
        rows = conn.execute(
            """
            SELECT u.id, u.display_name, u.xp, u.current_streak, u.longest_streak, u.last_study_date,
                   (SELECT COUNT(*) FROM user_mastered m WHERE m.user_id = u.id) AS mastered_cnt,
                   (SELECT COUNT(*) FROM user_badges b WHERE b.user_id = u.id) AS badge_cnt
            FROM users u
            ORDER BY u.xp DESC, mastered_cnt DESC, u.longest_streak DESC, u.id ASC
            LIMIT 15
            """
        ).fetchall()
        today = today_date_str()
        yesterday = yesterday_date_str()
        board = []
        for idx, r in enumerate(rows, start=1):
            streak = r["current_streak"] or 0
            if (r["last_study_date"] or "") not in (today, yesterday):
                streak = 0
            board.append(
                {
                    "rank": idx,
                    "userId": r["id"],
                    "displayName": r["display_name"],
                    "xp": r["xp"] or 0,
                    "currentStreak": streak,
                    "longestStreak": r["longest_streak"] or 0,
                    "masteredCount": r["mastered_cnt"] or 0,
                    "badgeCount": r["badge_cnt"] or 0,
                }
            )
        return cache_set("leaderboard", board)

    def fetch_public_stats_and_feed(conn) -> dict:
        cached = cache_get("community_stats", 30.0)
        if cached is not None:
            return cached
        users_cnt = conn.execute("SELECT COUNT(*) AS cnt FROM users").fetchone()["cnt"]
        vocab_cnt = conn.execute("SELECT COUNT(*) AS cnt FROM public_vocab WHERE status = 'approved'").fetchone()["cnt"]
        quiz_cnt = conn.execute("SELECT COUNT(*) AS cnt FROM quiz_attempts").fetchone()["cnt"]
        recent = conn.execute(
            """
            SELECT author_name, score, total, accuracy, quiz_mode, created_at
            FROM quiz_attempts
            ORDER BY id DESC
            LIMIT 8
            """
        ).fetchall()
        result = {
            "totalUsers": users_cnt,
            "totalPublicVocab": vocab_cnt,
            "totalQuizAttempts": quiz_cnt,
            "recentQuizzes": [
                {
                    "authorName": r["author_name"],
                    "score": r["score"],
                    "total": r["total"],
                    "accuracy": r["accuracy"],
                    "quizMode": r["quiz_mode"],
                    "createdAt": r["created_at"],
                }
                for r in recent
            ],
        }
        return cache_set("community_stats", result)

    # ================= PAGES & SERVICE WORKER =================
    @application.route("/")
    def index():
        return render_template("index.html")

    @application.route("/sw.js")
    def service_worker():
        resp = send_from_directory(application.static_folder, "sw.js")
        resp.headers["Service-Worker-Allowed"] = "/"
        resp.headers["Cache-Control"] = "no-cache"
        return resp

    @application.route("/api/bootstrap", methods=["GET"])
    def api_bootstrap():
        conn = get_connection()
        try:
            user = get_current_user(conn)
            bundle = (
                fetch_full_user_bundle(conn, user["id"])
                if user
                else {
                    "user": None,
                    "masteredIds": [],
                    "selectedIds": None,
                    "srsMap": {},
                    "notebook": [],
                    "completedLessons": [],
                    "earnedBadges": [],
                    "studyDays": {},
                }
            )
            extra_ids = set()
            if bundle.get("selectedIds"):
                extra_ids.update(bundle["selectedIds"])
            if bundle.get("notebook"):
                extra_ids.update(n["itemId"] for n in bundle["notebook"])
            if bundle.get("srsMap"):
                extra_ids.update(bundle["srsMap"].keys())

            vocab_topics, total_vocab_count = fetch_vocab_topics(conn)
            return jsonify(
                {
                    **bundle,
                    "todayDate": today_date_str(),
                    "kanaCategories": KANA_CATEGORIES,
                    "kanaRows": KANA_ROWS,
                    "kanaItems": fetch_kana_items(conn),
                    "kanaNotes": KANA_NOTES,
                    "publicVocab": fetch_core_public_vocab(conn, extra_ids=extra_ids),
                    "vocabTopics": vocab_topics,
                    "totalVocabCount": total_vocab_count,
                    "lessons": LESSONS_BY_LEVEL,
                    "grammarExercises": GRAMMAR_FILL_EXERCISES,
                    "speakingItems": SPEAKING_PRACTICE_ITEMS,
                    "badgeDefinitions": BADGE_DEFINITIONS,
                    "leaderboard": fetch_public_leaderboard(conn),
                    "community": fetch_public_stats_and_feed(conn),
                }
            )
        finally:
            conn.close()

    # ================= AUTHENTICATION =================
    @application.route("/api/auth/register", methods=["POST"])
    def api_register():
        data = request.get_json(silent=True) or {}
        username = str(data.get("username") or "").strip()
        display_name = str(data.get("displayName") or "").strip() or username
        password = str(data.get("password") or "")

        if not USERNAME_RE.match(username):
            return (
                jsonify(
                    {
                        "error": "Tên đăng nhập cần từ 3 đến 30 ký tự, chỉ gồm chữ cái không dấu, chữ số hoặc dấu gạch dưới (_)."
                    }
                ),
                400,
            )
        if len(display_name) > 50:
            return jsonify({"error": "Tên hiển thị tối đa 50 ký tự."}), 400
        if len(password) < 6:
            return jsonify({"error": "Mật khẩu cần tối thiểu 6 ký tự."}), 400

        guest_mastered = data.get("guestMasteredIds") or []
        guest_selected = data.get("guestSelectedIds") or []

        conn = get_connection()
        try:
            exists = conn.execute(
                "SELECT id FROM users WHERE LOWER(username) = LOWER(?)", (username,)
            ).fetchone()
            if exists:
                return jsonify({"error": "Tên đăng nhập này đã được sử dụng."}), 409

            now = utc_now_iso()
            pw_hash = generate_password_hash(password)
            with conn:
                cur = conn.execute(
                    """
                    INSERT INTO users (username, display_name, password_hash, created_at)
                    VALUES (?, ?, ?, ?)
                    RETURNING id
                    """,
                    (username, display_name, pw_hash, now),
                )
                user_id = cur.fetchone()["id"]

                if isinstance(guest_mastered, list) and guest_mastered:
                    for item_id in guest_mastered[:500]:
                        if isinstance(item_id, str) and item_id:
                            conn.execute(
                                "INSERT INTO user_mastered (user_id, item_id, created_at) VALUES (?, ?, ?) ON CONFLICT DO NOTHING",
                                (user_id, item_id, now),
                            )
                    record_study_activity(conn, user_id, xp_gain=len(guest_mastered[:50]) * 2)

                if isinstance(guest_selected, list):
                    for item_id in guest_selected[:500]:
                        if isinstance(item_id, str) and item_id:
                            conn.execute(
                                "INSERT INTO user_selected (user_id, item_id) VALUES (?, ?) ON CONFLICT DO NOTHING",
                                (user_id, item_id),
                            )

                evaluate_and_award_badges(conn, user_id)

            session["user_id"] = user_id
            bundle = fetch_full_user_bundle(conn, user_id)
            return (
                jsonify(
                    {
                        **bundle,
                        "leaderboard": fetch_public_leaderboard(conn),
                        "community": fetch_public_stats_and_feed(conn),
                    }
                ),
                201,
            )
        finally:
            conn.close()

    @application.route("/api/auth/login", methods=["POST"])
    def api_login():
        data = request.get_json(silent=True) or {}
        username = str(data.get("username") or "").strip()
        password = str(data.get("password") or "")

        if not username or not password:
            return jsonify({"error": "Vui lòng nhập đầy đủ tên đăng nhập và mật khẩu."}), 400

        conn = get_connection()
        try:
            row = conn.execute(
                "SELECT * FROM users WHERE LOWER(username) = LOWER(?)", (username,)
            ).fetchone()
            if not row or not check_password_hash(row["password_hash"], password):
                return jsonify({"error": "Tên đăng nhập hoặc mật khẩu không đúng."}), 401
            if "is_locked" in row.keys() and row["is_locked"]:
                return jsonify({"error": "Tài khoản này đang bị tạm khoá bởi quản trị viên."}), 403

            session["user_id"] = row["id"]
            bundle = fetch_full_user_bundle(conn, row["id"])
            return jsonify(
                {
                    **bundle,
                    "leaderboard": fetch_public_leaderboard(conn),
                }
            )
        finally:
            conn.close()

    @application.route("/api/auth/logout", methods=["POST"])
    def api_logout():
        session.pop("user_id", None)
        return jsonify({"ok": True})

    # ================= PUBLIC VOCABULARY (SERVER-PAGINATED) =================
    @application.route("/api/vocab", methods=["GET"])
    def api_list_vocab():
        q = (request.args.get("q") or "").strip().lower()
        topic = (request.args.get("topic") or "all").strip()
        origin = (request.args.get("origin") or "all").strip()
        try:
            page = max(1, int(request.args.get("page", 1)))
            page_size = min(100, max(8, int(request.args.get("pageSize", 24))))
        except ValueError:
            page, page_size = 1, 24

        conn = get_connection()
        try:
            user = get_current_user(conn) if origin == "mine" else None
            where_parts = ["status = 'approved'"]
            params = []

            if topic and topic != "all":
                where_parts.append("topic = ?")
                params.append(topic)
            if origin == "seed":
                where_parts.append("is_seed = 1")
            elif origin == "community":
                where_parts.append("is_seed = 0")
            elif origin == "mine":
                if not user:
                    return jsonify({"items": [], "publicVocab": [], "total": 0, "page": 1, "pageSize": page_size})
                where_parts.append("author_id = ?")
                params.append(user["id"])

            if q:
                like_q = f"%{q}%"
                where_parts.append(
                    "(LOWER(kana) LIKE ? OR LOWER(kanji) LIKE ? OR LOWER(romaji) LIKE ? OR LOWER(meaning) LIKE ? OR LOWER(author_name) LIKE ?)"
                )
                params.extend([like_q] * 5)

            where_sql = " AND ".join(where_parts)
            total = conn.execute(f"SELECT COUNT(*) AS c FROM public_vocab WHERE {where_sql}", tuple(params)).fetchone()["c"]
            offset = (page - 1) * page_size
            rows = conn.execute(
                f"""
                SELECT id, kana, kanji, romaji, meaning, topic, example,
                       author_id, author_name, is_seed, status, created_at
                FROM public_vocab
                WHERE {where_sql}
                ORDER BY is_seed ASC, created_at DESC, id ASC
                LIMIT ? OFFSET ?
                """,
                tuple(params + [page_size, offset]),
            ).fetchall()
            items = [serialize_vocab_row(r) for r in rows]
            vocab_topics, total_vocab_count = fetch_vocab_topics(conn)
            return jsonify(
                {
                    "items": items,
                    "publicVocab": items,
                    "total": total,
                    "page": page,
                    "pageSize": page_size,
                    "vocabTopics": vocab_topics,
                    "totalVocabCount": total_vocab_count,
                }
            )
        finally:
            conn.close()

    @application.route("/api/vocab", methods=["POST"])
    @login_required
    def api_create_public_vocab():
        data = request.get_json(silent=True) or {}
        kana = str(data.get("kana") or "").strip()
        kanji = str(data.get("kanji") or "").strip()
        romaji = str(data.get("romaji") or "").strip()
        meaning = str(data.get("meaning") or "").strip()
        topic = str(data.get("topic") or "").strip() or "Cộng đồng đóng góp"
        example = str(data.get("example") or "").strip()

        if not kana or not romaji or not meaning:
            return jsonify({"error": "Vui lòng nhập đầy đủ Chữ Kana, Romaji và Nghĩa tiếng Việt."}), 400
        if len(kana) > 80 or len(kanji) > 80 or len(romaji) > 120 or len(meaning) > 200 or len(topic) > 80 or len(example) > 250:
            return jsonify({"error": "Nội dung nhập vượt quá độ dài cho phép."}), 400

        conn = get_connection()
        try:
            user = get_current_user(conn)
            vocab_id = f"pub_{uuid.uuid4().hex[:12]}"
            now = utc_now_iso()
            initial_status = "approved" if user.get("role") == "admin" else "pending"
            with conn:
                conn.execute(
                    """
                    INSERT INTO public_vocab (
                        id, kana, kanji, romaji, meaning, topic, example,
                        author_id, author_name, is_seed, status, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?)
                    """,
                    (
                        vocab_id,
                        kana,
                        kanji,
                        romaji,
                        meaning,
                        topic,
                        example,
                        user["id"],
                        user["displayName"],
                        initial_status,
                        now,
                    ),
                )
                if initial_status == "pending":
                    log_admin_action(conn, user["displayName"], "Từ vựng", f"Gửi từ mới chờ duyệt: {kana}", "Mới", 201)
                record_study_activity(conn, user["id"], xp_gain=15)
                new_badges = evaluate_and_award_badges(conn, user["id"])
            invalidate_vocab_cache()

            row = conn.execute("SELECT * FROM public_vocab WHERE id = ?", (vocab_id,)).fetchone()
            bundle = fetch_full_user_bundle(conn, user["id"])
            return (
                jsonify(
                    {
                        "item": serialize_vocab_row(row),
                        "pendingReview": initial_status == "pending",
                        "newBadges": new_badges,
                        "user": bundle["user"],
                        "earnedBadges": bundle["earnedBadges"],
                        "studyDays": bundle["studyDays"],
                        "leaderboard": fetch_public_leaderboard(conn),
                        "community": fetch_public_stats_and_feed(conn),
                    }
                ),
                201,
            )
        finally:
            conn.close()

    @application.route("/api/vocab/<vocab_id>", methods=["DELETE"])
    @login_required
    def api_delete_public_vocab(vocab_id: str):
        conn = get_connection()
        try:
            user = get_current_user(conn)
            row = conn.execute(
                "SELECT id, author_id, is_seed FROM public_vocab WHERE id = ?",
                (vocab_id,),
            ).fetchone()
            if not row:
                return jsonify({"error": "Không tìm thấy từ vựng này."}), 404
            if row["is_seed"]:
                return jsonify({"error": "Không thể xoá từ vựng mặc định của hệ thống."}), 403
            if row["author_id"] != user["id"]:
                return jsonify({"error": "Bạn chỉ có thể xoá từ vựng do chính bạn đóng góp."}), 403

            with conn:
                conn.execute("DELETE FROM public_vocab WHERE id = ?", (vocab_id,))
                conn.execute("DELETE FROM user_mastered WHERE item_id = ?", (vocab_id,))
                conn.execute("DELETE FROM user_selected WHERE item_id = ?", (vocab_id,))
                conn.execute("DELETE FROM user_srs WHERE item_id = ?", (vocab_id,))
                conn.execute("DELETE FROM user_notebook WHERE item_id = ?", (vocab_id,))
            return jsonify({"ok": True, "community": fetch_public_stats_and_feed(conn)})
        finally:
            conn.close()

    # ================= SRS & NOTEBOOK =================
    @application.route("/api/srs/review", methods=["POST"])
    @login_required
    def api_srs_review():
        data = request.get_json(silent=True) or {}
        item_id = str(data.get("itemId") or "").strip()
        try:
            grade = int(data.get("grade", 2))
        except (TypeError, ValueError):
            grade = 2
        grade = max(0, min(3, grade))

        if not item_id:
            return jsonify({"error": "Thiếu mã thẻ SRS."}), 400

        conn = get_connection()
        try:
            user = get_current_user(conn)
            prev = conn.execute(
                "SELECT repetitions, interval_days, ease_factor FROM user_srs WHERE user_id = ? AND item_id = ?",
                (user["id"], item_id),
            ).fetchone()
            prev_reps = prev["repetitions"] if prev else 0
            prev_ivl = prev["interval_days"] if prev else 0.0
            prev_ease = prev["ease_factor"] if prev else 2.5

            reps, ivl, ease, next_rev = compute_sm2_schedule(prev_reps, prev_ivl, prev_ease, grade)
            now = utc_now_iso()

            with conn:
                conn.execute(
                    """
                    INSERT INTO user_srs (user_id, item_id, repetitions, interval_days, ease_factor, next_review_at, last_grade, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(user_id, item_id) DO UPDATE SET
                        repetitions = excluded.repetitions,
                        interval_days = excluded.interval_days,
                        ease_factor = excluded.ease_factor,
                        next_review_at = excluded.next_review_at,
                        last_grade = excluded.last_grade,
                        updated_at = excluded.updated_at
                    """,
                    (user["id"], item_id, reps, ivl, ease, next_rev, grade, now),
                )
                conn.execute(
                    "UPDATE users SET srs_reviews_count = srs_reviews_count + 1 WHERE id = ?",
                    (user["id"],),
                )
                if grade >= 2:
                    conn.execute(
                        "INSERT INTO user_mastered (user_id, item_id, created_at) VALUES (?, ?, ?) ON CONFLICT DO NOTHING",
                        (user["id"], item_id, now),
                    )
                elif grade == 0:
                    conn.execute(
                        "DELETE FROM user_mastered WHERE user_id = ? AND item_id = ?",
                        (user["id"], item_id),
                    )

                xp_gain = 4 if grade >= 2 else 2
                record_study_activity(conn, user["id"], xp_gain=xp_gain)
                new_badges = evaluate_and_award_badges(conn, user["id"])

            bundle = fetch_full_user_bundle(conn, user["id"])
            return jsonify(
                {
                    "ok": True,
                    "srsCard": bundle["srsMap"].get(item_id),
                    "masteredIds": bundle["masteredIds"],
                    "user": bundle["user"],
                    "earnedBadges": bundle["earnedBadges"],
                    "studyDays": bundle["studyDays"],
                    "newBadges": new_badges,
                }
            )
        finally:
            conn.close()

    @application.route("/api/notebook", methods=["POST"])
    @login_required
    def api_save_notebook():
        data = request.get_json(silent=True) or {}
        item_id = str(data.get("itemId") or "").strip()
        note = str(data.get("note") or "").strip()[:300]
        if not item_id:
            return jsonify({"error": "Thiếu mã từ cần lưu vào sổ tay."}), 400

        conn = get_connection()
        try:
            user = get_current_user(conn)
            now = utc_now_iso()
            with conn:
                conn.execute(
                    """
                    INSERT INTO user_notebook (user_id, item_id, note, created_at)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT(user_id, item_id) DO UPDATE SET note = excluded.note
                    """,
                    (user["id"], item_id, note, now),
                )
            bundle = fetch_full_user_bundle(conn, user["id"])
            return jsonify({"ok": True, "notebook": bundle["notebook"]})
        finally:
            conn.close()

    @application.route("/api/notebook/<item_id>", methods=["DELETE"])
    @login_required
    def api_delete_notebook(item_id: str):
        conn = get_connection()
        try:
            user = get_current_user(conn)
            with conn:
                conn.execute(
                    "DELETE FROM user_notebook WHERE user_id = ? AND item_id = ?",
                    (user["id"], item_id),
                )
            bundle = fetch_full_user_bundle(conn, user["id"])
            return jsonify({"ok": True, "notebook": bundle["notebook"]})
        finally:
            conn.close()

    # ================= PROGRESS, LESSONS, 4 SKILLS & REMINDERS =================
    @application.route("/api/progress/mastered", methods=["POST"])
    @login_required
    def api_set_mastered():
        data = request.get_json(silent=True) or {}
        item_id = str(data.get("itemId") or "").strip()
        mastered = bool(data.get("mastered"))
        if not item_id:
            return jsonify({"error": "Thiếu mã mục học."}), 400

        conn = get_connection()
        try:
            user = get_current_user(conn)
            with conn:
                if mastered:
                    conn.execute(
                        "INSERT INTO user_mastered (user_id, item_id, created_at) VALUES (?, ?, ?) ON CONFLICT DO NOTHING",
                        (user["id"], item_id, utc_now_iso()),
                    )
                    record_study_activity(conn, user["id"], xp_gain=3)
                else:
                    conn.execute(
                        "DELETE FROM user_mastered WHERE user_id = ? AND item_id = ?",
                        (user["id"], item_id),
                    )
                new_badges = evaluate_and_award_badges(conn, user["id"])
            bundle = fetch_full_user_bundle(conn, user["id"])
            return jsonify(
                {
                    "ok": True,
                    "user": bundle["user"],
                    "earnedBadges": bundle["earnedBadges"],
                    "studyDays": bundle["studyDays"],
                    "newBadges": new_badges,
                }
            )
        finally:
            conn.close()

    @application.route("/api/progress/selected", methods=["PUT"])
    @login_required
    def api_sync_selected():
        data = request.get_json(silent=True) or {}
        selected_ids = data.get("selectedIds")
        if not isinstance(selected_ids, list):
            return jsonify({"error": "Danh sách lựa chọn không hợp lệ."}), 400

        clean_ids = [str(x).strip() for x in selected_ids[:600] if isinstance(x, str) and x.strip()]
        conn = get_connection()
        try:
            user = get_current_user(conn)
            with conn:
                conn.execute("DELETE FROM user_selected WHERE user_id = ?", (user["id"],))
                conn.executemany(
                    "INSERT INTO user_selected (user_id, item_id) VALUES (?, ?) ON CONFLICT DO NOTHING",
                    [(user["id"], iid) for iid in clean_ids],
                )
            return jsonify({"ok": True, "count": len(clean_ids)})
        finally:
            conn.close()

    @application.route("/api/lessons/<lesson_id>/complete", methods=["POST"])
    @login_required
    def api_complete_lesson(lesson_id: str):
        lesson = next((l for l in LESSONS_BY_LEVEL if l["id"] == lesson_id), None)
        if not lesson:
            return jsonify({"error": "Không tìm thấy bài học."}), 404

        conn = get_connection()
        try:
            user = get_current_user(conn)
            already = conn.execute(
                "SELECT 1 FROM user_lessons WHERE user_id = ? AND lesson_id = ?",
                (user["id"], lesson_id),
            ).fetchone()
            with conn:
                conn.execute(
                    "INSERT INTO user_lessons (user_id, lesson_id, completed_at) VALUES (?, ?, ?) ON CONFLICT DO NOTHING",
                    (user["id"], lesson_id, utc_now_iso()),
                )
                xp_reward = 5 if already else int(lesson.get("xpReward", 30))
                record_study_activity(conn, user["id"], xp_gain=xp_reward)
                new_badges = evaluate_and_award_badges(conn, user["id"])
            bundle = fetch_full_user_bundle(conn, user["id"])
            return jsonify(
                {
                    "ok": True,
                    "completedLessons": bundle["completedLessons"],
                    "user": bundle["user"],
                    "earnedBadges": bundle["earnedBadges"],
                    "studyDays": bundle["studyDays"],
                    "leaderboard": fetch_public_leaderboard(conn),
                    "newBadges": new_badges,
                }
            )
        finally:
            conn.close()

    @application.route("/api/skills/complete", methods=["POST"])
    @login_required
    def api_complete_skill():
        data = request.get_json(silent=True) or {}
        skill = str(data.get("skill") or "").strip().lower()
        if skill not in VALID_SKILLS:
            return jsonify({"error": "Kỹ năng không hợp lệ."}), 400

        conn = get_connection()
        try:
            user = get_current_user(conn)
            row = conn.execute("SELECT skills_mask FROM users WHERE id = ?", (user["id"],)).fetchone()
            current_set = {s for s in (row["skills_mask"] or "").split(",") if s in VALID_SKILLS}
            current_set.add(skill)
            new_mask = ",".join(sorted(current_set))

            with conn:
                conn.execute("UPDATE users SET skills_mask = ? WHERE id = ?", (new_mask, user["id"]))
                record_study_activity(conn, user["id"], xp_gain=8)
                new_badges = evaluate_and_award_badges(conn, user["id"])
            bundle = fetch_full_user_bundle(conn, user["id"])
            return jsonify(
                {
                    "ok": True,
                    "user": bundle["user"],
                    "earnedBadges": bundle["earnedBadges"],
                    "studyDays": bundle["studyDays"],
                    "newBadges": new_badges,
                }
            )
        finally:
            conn.close()

    @application.route("/api/settings/reminder", methods=["PUT"])
    @login_required
    def api_update_reminder():
        data = request.get_json(silent=True) or {}
        rem_time = str(data.get("reminderTime") or "20:00").strip()
        if not re.match(r"^\d{2}:\d{2}$", rem_time):
            rem_time = "20:00"
        enabled = 1 if data.get("reminderEnabled") else 0

        conn = get_connection()
        try:
            user = get_current_user(conn)
            with conn:
                conn.execute(
                    "UPDATE users SET reminder_time = ?, reminder_enabled = ? WHERE id = ?",
                    (rem_time, enabled, user["id"]),
                )
            bundle = fetch_full_user_bundle(conn, user["id"])
            return jsonify({"ok": True, "user": bundle["user"]})
        finally:
            conn.close()

    @application.route("/api/quiz/attempt", methods=["POST"])
    def api_record_quiz_attempt():
        data = request.get_json(silent=True) or {}
        try:
            score = int(data.get("score", 0))
            total = int(data.get("total", 0))
        except (TypeError, ValueError):
            return jsonify({"error": "Điểm số không hợp lệ."}), 400

        if total <= 0 or score < 0 or score > total:
            return jsonify({"error": "Dữ liệu bài kiểm tra không hợp lệ."}), 400

        quiz_mode = str(data.get("quizMode") or "mixed")[:50]
        accuracy = round((score / total) * 100)

        conn = get_connection()
        try:
            user = get_current_user(conn)
            author_name = user["displayName"] if user else "Khách"
            user_id = user["id"] if user else None
            new_badges = []
            with conn:
                conn.execute(
                    """
                    INSERT INTO quiz_attempts (user_id, author_name, score, total, accuracy, quiz_mode, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (user_id, author_name, score, total, accuracy, quiz_mode, utc_now_iso()),
                )
                if user_id:
                    xp_gain = score * 3 + (10 if accuracy == 100 and total >= 5 else 0)
                    record_study_activity(conn, user_id, xp_gain=xp_gain)
                    trigger = "perfect_quiz_10" if (accuracy == 100 and total >= 10) else ""
                    new_badges = evaluate_and_award_badges(conn, user_id, extra_Trigger=trigger)

            resp = {
                "ok": True,
                "community": fetch_public_stats_and_feed(conn),
                "leaderboard": fetch_public_leaderboard(conn),
                "newBadges": new_badges,
            }
            if user_id:
                bundle = fetch_full_user_bundle(conn, user_id)
                resp["user"] = bundle["user"]
                resp["earnedBadges"] = bundle["earnedBadges"]
                resp["studyDays"] = bundle["studyDays"]
            return jsonify(resp), 201
        finally:
            conn.close()

    @application.route("/api/offline/sync", methods=["POST"])
    @login_required
    def api_offline_sync():
        """Đồng bộ hàng loạt thao tác đã thực hiện khi học ở Chế độ Offline."""
        data = request.get_json(silent=True) or {}
        actions = data.get("actions") or []
        if not isinstance(actions, list):
            return jsonify({"error": "Dữ liệu đồng bộ không hợp lệ."}), 400

        conn = get_connection()
        try:
            user = get_current_user(conn)
            now = utc_now_iso()
            with conn:
                for act in actions[:200]:
                    if not isinstance(act, dict):
                        continue
                    kind = act.get("kind")
                    if kind == "mastered":
                        iid = str(act.get("itemId") or "").strip()
                        if iid:
                            if act.get("mastered"):
                                conn.execute(
                                    "INSERT INTO user_mastered (user_id, item_id, created_at) VALUES (?, ?, ?) ON CONFLICT DO NOTHING",
                                    (user["id"], iid, now),
                                )
                            else:
                                conn.execute(
                                    "DELETE FROM user_mastered WHERE user_id = ? AND item_id = ?",
                                    (user["id"], iid),
                                )
                    elif kind == "srs":
                        iid = str(act.get("itemId") or "").strip()
                        grade = max(0, min(3, int(act.get("grade", 2))))
                        if iid:
                            prev = conn.execute(
                                "SELECT repetitions, interval_days, ease_factor FROM user_srs WHERE user_id = ? AND item_id = ?",
                                (user["id"], iid),
                            ).fetchone()
                            reps, ivl, ease, next_rev = compute_sm2_schedule(
                                prev["repetitions"] if prev else 0,
                                prev["interval_days"] if prev else 0.0,
                                prev["ease_factor"] if prev else 2.5,
                                grade,
                            )
                            conn.execute(
                                """
                                INSERT INTO user_srs (user_id, item_id, repetitions, interval_days, ease_factor, next_review_at, last_grade, updated_at)
                                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                                ON CONFLICT(user_id, item_id) DO UPDATE SET
                                    repetitions = excluded.repetitions,
                                    interval_days = excluded.interval_days,
                                    ease_factor = excluded.ease_factor,
                                    next_review_at = excluded.next_review_at,
                                    last_grade = excluded.last_grade,
                                    updated_at = excluded.updated_at
                                """,
                                (user["id"], iid, reps, ivl, ease, next_rev, grade, now),
                            )
                    elif kind == "notebook":
                        iid = str(act.get("itemId") or "").strip()
                        note = str(act.get("note") or "")[:300]
                        if iid:
                            conn.execute(
                                """
                                INSERT INTO user_notebook (user_id, item_id, note, created_at)
                                VALUES (?, ?, ?, ?)
                                ON CONFLICT(user_id, item_id) DO UPDATE SET note = excluded.note
                                """,
                                (user["id"], iid, note, now),
                            )
                if actions:
                    record_study_activity(conn, user["id"], xp_gain=min(40, len(actions) * 2))
                    evaluate_and_award_badges(conn, user["id"])

            bundle = fetch_full_user_bundle(conn, user["id"])
            return jsonify({"ok": True, **bundle, "leaderboard": fetch_public_leaderboard(conn)})
        finally:
            conn.close()

    @application.route("/api/leaderboard", methods=["GET"])
    def api_leaderboard():
        conn = get_connection()
        try:
            return jsonify({"leaderboard": fetch_public_leaderboard(conn)})
        finally:
            conn.close()

    # ================= ADMIN CONSOLE ROUTES & APIS =================
    @application.route("/admin")
    def admin_page():
        return render_template("admin.html")

    @application.route("/api/reports", methods=["POST"])
    @login_required
    def api_create_report():
        data = request.get_json(silent=True) or {}
        target_type = str(data.get("targetType") or "vocab").strip()[:30]
        target_id = str(data.get("targetId") or "").strip()[:120]
        target_title = str(data.get("targetTitle") or "").strip()[:120]
        excerpt = str(data.get("excerpt") or "").strip()[:240]
        reason = str(data.get("reason") or "Sai nghĩa").strip()[:60]
        detail = str(data.get("detail") or "").strip()[:400]
        if not target_title:
            return jsonify({"error": "Thiếu thông tin nội dung cần báo cáo."}), 400

        conn = get_connection()
        try:
            user = get_current_user(conn)
            now = utc_now_iso()
            with conn:
                cnt = conn.execute("SELECT COUNT(*) AS c FROM content_reports").fetchone()["c"]
                code = f"BC-{105 + cnt}"
                conn.execute(
                    """
                    INSERT INTO content_reports (
                        code, target_type, target_id, target_title, excerpt,
                        reason, detail, reporter_name, status, resolved_by, created_at, resolved_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'open', '', ?, '')
                    """,
                    (code, target_type, target_id, target_title, excerpt, reason, detail, user["displayName"], now),
                )
                log_admin_action(conn, user["displayName"], "Kiểm duyệt", f"Nhận báo cáo {code}: {target_title}", "Mới", 201)
            return jsonify({"ok": True, "code": code}), 201
        finally:
            conn.close()

    @application.route("/api/admin/overview", methods=["GET"])
    @admin_required
    def api_admin_overview():
        conn = get_connection()
        try:
            total_users = conn.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"]
            week_ago = (utc_now() - timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%SZ")
            new_users_7d = conn.execute(
                "SELECT COUNT(*) AS c FROM users WHERE created_at >= ?", (week_ago,)
            ).fetchone()["c"]

            approved_vocab = conn.execute(
                "SELECT COUNT(*) AS c FROM public_vocab WHERE status = 'approved'"
            ).fetchone()["c"]
            pending_vocab = conn.execute(
                "SELECT COUNT(*) AS c FROM public_vocab WHERE status = 'pending'"
            ).fetchone()["c"]
            approved_7d = conn.execute(
                "SELECT COUNT(*) AS c FROM public_vocab WHERE status = 'approved' AND created_at >= ?",
                (week_ago,),
            ).fetchone()["c"]
            today_prefix = utc_now().strftime("%Y-%m-%d")
            pending_today = conn.execute(
                "SELECT COUNT(*) AS c FROM public_vocab WHERE status = 'pending' AND created_at >= ?",
                (today_prefix,),
            ).fetchone()["c"]

            today_vn = today_date_str()
            today_study_users = conn.execute(
                "SELECT COUNT(*) AS c FROM user_study_days WHERE study_date = ?", (today_vn,)
            ).fetchone()["c"]
            today_quizzes = conn.execute(
                "SELECT COUNT(*) AS c FROM quiz_attempts WHERE created_at >= ?", (today_prefix,)
            ).fetchone()["c"]
            today_sessions = today_study_users + today_quizzes

            # Biểu đồ 7 ngày gần nhất
            vn_now = utc_now() + timedelta(hours=7)
            chart_7d = []
            for offset in range(6, -1, -1):
                day_dt = vn_now - timedelta(days=offset)
                day_str = day_dt.strftime("%Y-%m-%d")
                label = day_dt.strftime("%d/%m")
                cnt_study = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_study_days WHERE study_date = ?", (day_str,)
                ).fetchone()["c"]
                cnt_quiz = conn.execute(
                    "SELECT COUNT(*) AS c FROM quiz_attempts WHERE SUBSTR(created_at, 1, 10) = ?",
                    (day_str,),
                ).fetchone()["c"]
                chart_7d.append(
                    {
                        "date": day_str,
                        "label": label,
                        "count": cnt_study + cnt_quiz,
                        "isToday": offset == 0,
                    }
                )

            open_reports = conn.execute(
                "SELECT COUNT(*) AS c FROM content_reports WHERE status = 'open'"
            ).fetchone()["c"]

            logs_rows = conn.execute(
                "SELECT id, actor_name, category, action_text, status_label, http_code, created_at "
                "FROM admin_logs ORDER BY id DESC LIMIT 8"
            ).fetchall()
            recent_logs = [
                {
                    "id": r["id"],
                    "actorName": r["actor_name"],
                    "category": r["category"],
                    "actionText": r["action_text"],
                    "statusLabel": r["status_label"],
                    "httpCode": r["http_code"],
                    "createdAt": r["created_at"],
                }
                for r in logs_rows
            ]

            return jsonify(
                {
                    "dbEngine": "Neon PostgreSQL" if is_postgres() else "SQLite",
                    "dbOnline": True,
                    "todayDate": today_vn,
                    "kpis": {
                        "totalUsers": total_users,
                        "newUsers7d": new_users_7d,
                        "approvedVocab": approved_vocab,
                        "approved7d": approved_7d,
                        "pendingVocab": pending_vocab,
                        "pendingToday": pending_today,
                        "todaySessions": today_sessions,
                        "openReports": open_reports,
                    },
                    "chart7d": chart_7d,
                    "recentLogs": recent_logs,
                }
            )
        finally:
            conn.close()

    @application.route("/api/admin/vocab", methods=["GET"])
    @admin_required
    def api_admin_list_vocab():
        status_filter = (request.args.get("status") or "pending").strip()
        if status_filter not in {"pending", "approved", "hidden", "all"}:
            status_filter = "pending"
        q = (request.args.get("q") or "").strip().lower()
        try:
            page = max(1, int(request.args.get("page", 1)))
            page_size = min(100, max(5, int(request.args.get("pageSize", 12))))
        except ValueError:
            page, page_size = 1, 12

        conn = get_connection()
        try:
            counts = {
                "pending": conn.execute("SELECT COUNT(*) AS c FROM public_vocab WHERE status = 'pending'").fetchone()["c"],
                "approved": conn.execute("SELECT COUNT(*) AS c FROM public_vocab WHERE status = 'approved'").fetchone()["c"],
                "hidden": conn.execute("SELECT COUNT(*) AS c FROM public_vocab WHERE status = 'hidden'").fetchone()["c"],
            }

            where_parts = []
            params = []
            if status_filter != "all":
                where_parts.append("status = ?")
                params.append(status_filter)
            if q:
                like_q = f"%{q}%"
                where_parts.append(
                    "(LOWER(kana) LIKE ? OR LOWER(kanji) LIKE ? OR LOWER(romaji) LIKE ? OR LOWER(meaning) LIKE ? OR LOWER(author_name) LIKE ? OR LOWER(topic) LIKE ?)"
                )
                params.extend([like_q] * 6)

            where_sql = f"WHERE {' AND '.join(where_parts)}" if where_parts else ""
            total = conn.execute(f"SELECT COUNT(*) AS c FROM public_vocab {where_sql}", tuple(params)).fetchone()["c"]

            offset = (page - 1) * page_size
            rows = conn.execute(
                f"""
                SELECT id, kana, kanji, romaji, meaning, topic, example,
                       author_id, author_name, is_seed, status, created_at
                FROM public_vocab
                {where_sql}
                ORDER BY is_seed ASC, created_at DESC, id ASC
                LIMIT ? OFFSET ?
                """,
                tuple(params + [page_size, offset]),
            ).fetchall()

            return jsonify(
                {
                    "items": [serialize_vocab_row(r) for r in rows],
                    "total": total,
                    "page": page,
                    "pageSize": page_size,
                    "counts": counts,
                }
            )
        finally:
            conn.close()

    @application.route("/api/admin/vocab/<vocab_id>", methods=["PUT"])
    @admin_required
    def api_admin_update_vocab(vocab_id: str):
        data = request.get_json(silent=True) or {}
        conn = get_connection()
        try:
            admin_user = get_current_user(conn)
            row = conn.execute("SELECT * FROM public_vocab WHERE id = ?", (vocab_id,)).fetchone()
            if not row:
                return jsonify({"error": "Không tìm thấy từ vựng này."}), 404

            kana = str(data.get("kana") if data.get("kana") is not None else row["kana"]).strip()
            kanji = str(data.get("kanji") if data.get("kanji") is not None else row["kanji"]).strip()
            romaji = str(data.get("romaji") if data.get("romaji") is not None else row["romaji"]).strip()
            topic = str(data.get("topic") if data.get("topic") is not None else row["topic"]).strip() or "Cộng đồng đóng góp"
            meaning = str(data.get("meaning") if data.get("meaning") is not None else row["meaning"]).strip()
            example = str(data.get("example") if data.get("example") is not None else row["example"]).strip()
            status = str(data.get("status") if data.get("status") is not None else row["status"]).strip()
            if status not in {"pending", "approved", "hidden"}:
                status = row["status"] or "approved"

            if not kana or not romaji or not meaning:
                return jsonify({"error": "Kana, Romaji và Nghĩa là bắt buộc."}), 400

            with conn:
                conn.execute(
                    """
                    UPDATE public_vocab
                    SET kana = ?, kanji = ?, romaji = ?, topic = ?, meaning = ?, example = ?, status = ?
                    WHERE id = ?
                    """,
                    (kana, kanji, romaji, topic, meaning, example, status, vocab_id),
                )
                action_label = "Duyệt từ" if status == "approved" else ("Ẩn từ" if status == "hidden" else "Cập nhật từ")
                log_admin_action(conn, admin_user["displayName"], "Từ vựng", f"{action_label} {kana}", "Hoàn tất", 200)
            invalidate_vocab_cache()

            updated = conn.execute("SELECT * FROM public_vocab WHERE id = ?", (vocab_id,)).fetchone()
            return jsonify({"ok": True, "item": serialize_vocab_row(updated)})
        finally:
            conn.close()

    @application.route("/api/admin/vocab/bulk-approve", methods=["POST"])
    @admin_required
    def api_admin_bulk_approve_vocab():
        data = request.get_json(silent=True) or {}
        ids = [str(x).strip() for x in (data.get("ids") or []) if str(x).strip()]
        if not ids:
            return jsonify({"error": "Chưa chọn từ vựng nào."}), 400

        conn = get_connection()
        try:
            admin_user = get_current_user(conn)
            with conn:
                for vid in ids:
                    conn.execute("UPDATE public_vocab SET status = 'approved' WHERE id = ?", (vid,))
                log_admin_action(conn, admin_user["displayName"], "Từ vựng", f"Duyệt hàng loạt {len(ids)} từ vựng", "Hoàn tất", 200)
            invalidate_vocab_cache()
            return jsonify({"ok": True, "approvedCount": len(ids)})
        finally:
            conn.close()

    @application.route("/api/admin/vocab/<vocab_id>", methods=["DELETE"])
    @admin_required
    def api_admin_delete_vocab(vocab_id: str):
        conn = get_connection()
        try:
            admin_user = get_current_user(conn)
            row = conn.execute("SELECT id, kana FROM public_vocab WHERE id = ?", (vocab_id,)).fetchone()
            if not row:
                return jsonify({"error": "Không tìm thấy từ vựng này."}), 404
            with conn:
                conn.execute("DELETE FROM public_vocab WHERE id = ?", (vocab_id,))
                conn.execute("DELETE FROM user_mastered WHERE item_id = ?", (vocab_id,))
                conn.execute("DELETE FROM user_selected WHERE item_id = ?", (vocab_id,))
                conn.execute("DELETE FROM user_srs WHERE item_id = ?", (vocab_id,))
                conn.execute("DELETE FROM user_notebook WHERE item_id = ?", (vocab_id,))
                log_admin_action(conn, admin_user["displayName"], "Từ vựng", f"Xoá từ {row['kana']}", "Đã gỡ", 200)
            invalidate_vocab_cache()
            return jsonify({"ok": True})
        finally:
            conn.close()

    @application.route("/api/admin/lessons", methods=["GET"])
    @admin_required
    def api_admin_lessons():
        conn = get_connection()
        try:
            custom_rows = conn.execute("SELECT * FROM custom_lessons ORDER BY level ASC, order_no ASC").fetchall()
            custom_map = {r["id"]: r for r in custom_rows}

            merged = []
            for idx, lsn in enumerate(LESSONS_BY_LEVEL, start=1):
                cid = lsn["id"]
                ov = custom_map.pop(cid, None)
                merged.append(
                    {
                        "id": cid,
                        "level": ov["level"] if ov else (1 if idx <= 3 else (2 if idx <= 5 else 3)),
                        "orderNo": ov["order_no"] if ov else idx,
                        "title": ov["title"] if ov else lsn["title"],
                        "subtitle": ov["subtitle"] if ov else lsn.get("summary", ""),
                        "grammarNote": ov["grammar_note"] if ov else lsn.get("grammarNote", ""),
                        "sampleJp": ov["sample_jp"] if ov else (lsn.get("dialogue", [{}])[0].get("jp", "") if lsn.get("dialogue") else ""),
                        "xpReward": ov["xp_reward"] if ov else (20 + (idx - 1) * 5),
                        "status": ov["status"] if ov else "active",
                    }
                )
            for cid, ov in custom_map.items():
                merged.append(
                    {
                        "id": cid,
                        "level": ov["level"],
                        "orderNo": ov["order_no"],
                        "title": ov["title"],
                        "subtitle": ov["subtitle"],
                        "grammarNote": ov["grammar_note"],
                        "sampleJp": ov["sample_jp"],
                        "xpReward": ov["xp_reward"],
                        "status": ov["status"],
                    }
                )

            kana_cnt = conn.execute("SELECT COUNT(*) AS c FROM kana_items").fetchone()["c"]
            topic_rows = conn.execute(
                "SELECT topic, COUNT(*) AS c FROM public_vocab WHERE status = 'approved' GROUP BY topic ORDER BY c DESC LIMIT 12"
            ).fetchall()
            decks = [
                {"name": "Hiragana cơ bản", "count": 104, "status": "Đang dùng"},
                {"name": "Katakana cơ bản", "count": 104, "status": "Đang dùng"},
            ] + [{"name": r["topic"], "count": r["c"], "status": "Đang dùng"} for r in topic_rows]

            return jsonify(
                {
                    "lessons": merged,
                    "kanaCount": kana_cnt,
                    "deckCount": len(decks),
                    "seedValid": kana_cnt == 208,
                    "decks": decks,
                }
            )
        finally:
            conn.close()

    @application.route("/api/admin/lessons", methods=["POST"])
    @admin_required
    def api_admin_save_lesson():
        data = request.get_json(silent=True) or {}
        lid = str(data.get("id") or f"lesson_{uuid.uuid4().hex[:8]}").strip()
        title = str(data.get("title") or "").strip()
        if not title:
            return jsonify({"error": "Tên bài học là bắt buộc."}), 400
        try:
            level = max(1, min(3, int(data.get("level", 1))))
            order_no = max(1, int(data.get("orderNo", 1)))
            xp_reward = max(5, min(200, int(data.get("xpReward", 20))))
        except (TypeError, ValueError):
            level, order_no, xp_reward = 1, 1, 20

        subtitle = str(data.get("subtitle") or "").strip()
        grammar_note = str(data.get("grammarNote") or "").strip()
        sample_jp = str(data.get("sampleJp") or "").strip()
        status = str(data.get("status") or "active").strip()
        if status not in {"active", "draft"}:
            status = "active"

        conn = get_connection()
        try:
            admin_user = get_current_user(conn)
            now = utc_now_iso()
            with conn:
                conn.execute(
                    """
                    INSERT INTO custom_lessons (id, level, order_no, title, subtitle, grammar_note, sample_jp, xp_reward, status, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        level = excluded.level,
                        order_no = excluded.order_no,
                        title = excluded.title,
                        subtitle = excluded.subtitle,
                        grammar_note = excluded.grammar_note,
                        sample_jp = excluded.sample_jp,
                        xp_reward = excluded.xp_reward,
                        status = excluded.status,
                        updated_at = excluded.updated_at
                    """,
                    (lid, level, order_no, title, subtitle, grammar_note, sample_jp, xp_reward, status, now),
                )
                log_admin_action(conn, admin_user["displayName"], "Lộ trình", f"Cập nhật bài học: {title}", "Cập nhật", 200)
            return jsonify({"ok": True, "id": lid})
        finally:
            conn.close()

    @application.route("/api/admin/seed-check", methods=["POST"])
    @admin_required
    def api_admin_seed_check():
        data = request.get_json(silent=True) or {}
        run_seed = bool(data.get("runSeed", False))
        conn = get_connection()
        try:
            admin_user = get_current_user(conn)
            if run_seed:
                now = utc_now_iso()
                kana_rows = build_kana_items()
                with conn:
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
                                item["id"], item["script"], item["category"], item["rowKey"],
                                item["groupLabel"], item["groupDesc"], item["char"], item["pairChar"],
                                item["romaji"], json.dumps(item["acceptedRomaji"], ensure_ascii=False),
                                item["slot"], item["exampleJp"], item["exampleRomaji"], item["exampleVi"],
                                item["sortOrder"],
                            )
                            for item in kana_rows
                        ],
                    )
                    conn.executemany(
                        """
                        INSERT INTO public_vocab (
                            id, kana, kanji, romaji, meaning, topic, example,
                            author_id, author_name, is_seed, status, created_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, NULL, 'Hệ thống', 1, 'approved', ?)
                        ON CONFLICT DO NOTHING
                        """,
                        [
                            (v["code"], v["kana"], v["kanji"], v["romaji"], v["meaning"], v["topic"], v["example"], now)
                            for v in SAMPLE_VOCAB
                        ],
                    )
                    log_admin_action(conn, admin_user["displayName"], "Hệ thống", "Chạy Seed mẫu idempotent", "Hoàn tất", 200)
            else:
                with conn:
                    log_admin_action(conn, admin_user["displayName"], "Hệ thống", "Kiểm tra Seed mẫu", "Hoàn tất", 200)

            kana_cnt = conn.execute("SELECT COUNT(*) AS c FROM kana_items").fetchone()["c"]
            vocab_cnt = conn.execute("SELECT COUNT(*) AS c FROM public_vocab").fetchone()["c"]
            return jsonify({"ok": True, "kanaCount": kana_cnt, "vocabCount": vocab_cnt, "valid": kana_cnt == 208})
        finally:
            conn.close()

    @application.route("/api/admin/users", methods=["GET"])
    @admin_required
    def api_admin_list_users():
        role_filter = (request.args.get("role") or "all").strip()
        q = (request.args.get("q") or "").strip().lower()
        try:
            page = max(1, int(request.args.get("page", 1)))
            page_size = min(100, max(5, int(request.args.get("pageSize", 10))))
        except ValueError:
            page, page_size = 1, 10

        conn = get_connection()
        try:
            where_parts = []
            params = []
            if role_filter in {"admin", "member"}:
                where_parts.append("role = ?")
                params.append(role_filter)
            if q:
                like_q = f"%{q}%"
                where_parts.append("(LOWER(username) LIKE ? OR LOWER(display_name) LIKE ? OR LOWER(email) LIKE ?)")
                params.extend([like_q, like_q, like_q])
            where_sql = f"WHERE {' AND '.join(where_parts)}" if where_parts else ""

            total = conn.execute(f"SELECT COUNT(*) AS c FROM users {where_sql}", tuple(params)).fetchone()["c"]
            offset = (page - 1) * page_size
            rows = conn.execute(
                f"SELECT * FROM users {where_sql} ORDER BY id DESC LIMIT ? OFFSET ?",
                tuple(params + [page_size, offset]),
            ).fetchall()

            return jsonify(
                {
                    "users": [serialize_user_row(r) for r in rows],
                    "total": total,
                    "page": page,
                    "pageSize": page_size,
                }
            )
        finally:
            conn.close()

    @application.route("/api/admin/users/<int:target_uid>/role", methods=["PUT"])
    @admin_required
    def api_admin_toggle_user_role(target_uid: int):
        data = request.get_json(silent=True) or {}
        new_role = str(data.get("role") or "").strip()
        if new_role not in {"admin", "member"}:
            return jsonify({"error": "Vai trò không hợp lệ."}), 400

        conn = get_connection()
        try:
            admin_user = get_current_user(conn)
            row = conn.execute("SELECT * FROM users WHERE id = ?", (target_uid,)).fetchone()
            if not row:
                return jsonify({"error": "Không tìm thấy người dùng."}), 404
            if target_uid == admin_user["id"] and new_role != "admin":
                admin_cnt = conn.execute("SELECT COUNT(*) AS c FROM users WHERE role = 'admin'").fetchone()["c"]
                if admin_cnt <= 1:
                    return jsonify({"error": "Không thể gỡ quyền quản trị viên duy nhất."}), 400

            with conn:
                conn.execute("UPDATE users SET role = ? WHERE id = ?", (new_role, target_uid))
                log_admin_action(
                    conn,
                    admin_user["displayName"],
                    "Người dùng",
                    f"Đổi vai trò {row['display_name']} thành {'Admin' if new_role == 'admin' else 'Thành viên'}",
                    "Cập nhật",
                    200,
                )
            updated = conn.execute("SELECT * FROM users WHERE id = ?", (target_uid,)).fetchone()
            return jsonify({"ok": True, "user": serialize_user_row(updated)})
        finally:
            conn.close()

    @application.route("/api/admin/users/<int:target_uid>/lock", methods=["PUT"])
    @admin_required
    def api_admin_toggle_user_lock(target_uid: int):
        data = request.get_json(silent=True) or {}
        locked = 1 if data.get("isLocked") else 0
        conn = get_connection()
        try:
            admin_user = get_current_user(conn)
            if target_uid == admin_user["id"] and locked:
                return jsonify({"error": "Bạn không thể tự khoá tài khoản của chính mình."}), 400
            row = conn.execute("SELECT * FROM users WHERE id = ?", (target_uid,)).fetchone()
            if not row:
                return jsonify({"error": "Không tìm thấy người dùng."}), 404

            with conn:
                conn.execute("UPDATE users SET is_locked = ? WHERE id = ?", (locked, target_uid))
                action = "Khoá tài khoản" if locked else "Mở khoá tài khoản"
                log_admin_action(conn, admin_user["displayName"], "Người dùng", f"{action}: {row['display_name']}", "Hoàn tất", 200)
            updated = conn.execute("SELECT * FROM users WHERE id = ?", (target_uid,)).fetchone()
            return jsonify({"ok": True, "user": serialize_user_row(updated)})
        finally:
            conn.close()

    @application.route("/api/admin/reports", methods=["GET"])
    @admin_required
    def api_admin_list_reports():
        status_filter = (request.args.get("status") or "open").strip()
        conn = get_connection()
        try:
            open_rows = conn.execute(
                "SELECT * FROM content_reports WHERE status = 'open' ORDER BY id DESC"
            ).fetchall()
            resolved_rows = conn.execute(
                "SELECT * FROM content_reports WHERE status != 'open' ORDER BY id DESC LIMIT 20"
            ).fetchall()

            def ser(r):
                return {
                    "id": r["id"],
                    "code": r["code"],
                    "targetType": r["target_type"],
                    "targetId": r["target_id"],
                    "targetTitle": r["target_title"],
                    "excerpt": r["excerpt"],
                    "reason": r["reason"],
                    "detail": r["detail"],
                    "reporterName": r["reporter_name"],
                    "status": r["status"],
                    "resolvedBy": r["resolved_by"],
                    "createdAt": r["created_at"],
                    "resolvedAt": r["resolved_at"],
                }

            return jsonify(
                {
                    "filter": status_filter,
                    "openReports": [ser(r) for r in open_rows],
                    "resolvedReports": [ser(r) for r in resolved_rows],
                }
            )
        finally:
            conn.close()

    @application.route("/api/admin/reports/<int:report_id>/resolve", methods=["POST"])
    @admin_required
    def api_admin_resolve_report(report_id: int):
        data = request.get_json(silent=True) or {}
        decision = str(data.get("decision") or "kept").strip()
        if decision not in {"kept", "removed"}:
            return jsonify({"error": "Quyết định xử lý không hợp lệ."}), 400

        conn = get_connection()
        try:
            admin_user = get_current_user(conn)
            row = conn.execute("SELECT * FROM content_reports WHERE id = ?", (report_id,)).fetchone()
            if not row:
                return jsonify({"error": "Không tìm thấy báo cáo."}), 404

            now = utc_now_iso()
            with conn:
                conn.execute(
                    "UPDATE content_reports SET status = ?, resolved_by = ?, resolved_at = ? WHERE id = ?",
                    (decision, admin_user["displayName"], now, report_id),
                )
                if decision == "removed" and row["target_type"] == "vocab" and row["target_id"]:
                    conn.execute("UPDATE public_vocab SET status = 'hidden' WHERE id = ?", (row["target_id"],))
                label = "Giữ lại" if decision == "kept" else "Đã gỡ"
                log_admin_action(
                    conn,
                    admin_user["displayName"],
                    "Kiểm duyệt",
                    f"Xử lý {row['code']} ({row['target_title']})",
                    label,
                    200,
                )
            return jsonify({"ok": True})
        finally:
            conn.close()

    @application.route("/api/admin/system", methods=["GET"])
    @admin_required
    def api_admin_system():
        conn = get_connection()
        try:
            pg = is_postgres()
            kana_cnt = conn.execute("SELECT COUNT(*) AS c FROM kana_items").fetchone()["c"]
            vocab_cnt = conn.execute("SELECT COUNT(*) AS c FROM public_vocab").fetchone()["c"]
            user_cnt = conn.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"]
            logs = conn.execute(
                "SELECT id, actor_name, category, action_text, status_label, http_code, created_at "
                "FROM admin_logs ORDER BY id DESC LIMIT 12"
            ).fetchall()
            return jsonify(
                {
                    "engine": "Neon PostgreSQL" if pg else "SQLite",
                    "targetLabel": "Neon PostgreSQL (Cloud)" if pg else os.path.basename(DB_PATH),
                    "online": True,
                    "lastSync": (utc_now() + timedelta(hours=7)).strftime("%d/%m/%Y · %H:%M"),
                    "counts": {"kana": kana_cnt, "vocab": vocab_cnt, "users": user_cnt},
                    "logs": [
                        {
                            "id": r["id"],
                            "actorName": r["actor_name"],
                            "category": r["category"],
                            "actionText": r["action_text"],
                            "statusLabel": r["status_label"],
                            "httpCode": r["http_code"],
                            "createdAt": r["created_at"],
                        }
                        for r in logs
                    ],
                }
            )
        finally:
            conn.close()

    @application.route("/api/admin/export", methods=["GET"])
    @admin_required
    def api_admin_export():
        fmt = (request.args.get("format") or "json").strip().lower()
        conn = get_connection()
        try:
            admin_user = get_current_user(conn)
            rows = conn.execute(
                "SELECT id, kana, kanji, romaji, meaning, topic, example, author_name, status, created_at "
                "FROM public_vocab ORDER BY topic ASC, id ASC"
            ).fetchall()
            with conn:
                log_admin_action(conn, admin_user["displayName"], "Hệ thống", f"Xuất dữ liệu từ vựng ({fmt.upper()})", "Hoàn tất", 200)

            if fmt == "csv":
                buf = io.StringIO()
                writer = csv.writer(buf)
                writer.writerow(["id", "kana", "kanji", "romaji", "meaning", "topic", "example", "author_name", "status", "created_at"])
                for r in rows:
                    writer.writerow([r["id"], r["kana"], r["kanji"], r["romaji"], r["meaning"], r["topic"], r["example"], r["author_name"], r["status"], r["created_at"]])
                return Response(
                    "\ufeff" + buf.getvalue(),
                    mimetype="text/csv; charset=utf-8",
                    headers={"Content-Disposition": "attachment; filename=nihongo_vocab_export.csv"},
                )

            payload = [dict(r) for r in rows]
            return Response(
                json.dumps(payload, ensure_ascii=False, indent=2),
                mimetype="application/json; charset=utf-8",
                headers={"Content-Disposition": "attachment; filename=nihongo_vocab_export.json"},
            )
        finally:
            conn.close()

    return application


app = create_app()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    debug = os.environ.get("FLASK_DEBUG", "0") == "1"
    print(f"NihonGo (Python Flask) đang chạy tại: http://127.0.0.1:{port}")
    app.run(host="0.0.0.0", port=port, debug=debug)
