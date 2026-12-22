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

import json
import os
import re
import secrets
import uuid
from datetime import timedelta
from functools import wraps

from flask import Flask, jsonify, render_template, request, send_from_directory, session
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
    get_connection,
    init_db,
    today_date_str,
    utc_now,
    utc_now_iso,
    yesterday_date_str,
)
from seed_data import KANA_CATEGORIES, KANA_ROWS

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
        return serialize_user_row(row)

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
                    "INSERT OR IGNORE INTO user_badges (user_id, badge_code, earned_at) VALUES (?, ?, ?)",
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
            "createdAt": row["created_at"],
        }

    def fetch_public_vocab(conn) -> list:
        rows = conn.execute(
            """
            SELECT id, kana, kanji, romaji, meaning, topic, example,
                   author_id, author_name, is_seed, created_at
            FROM public_vocab
            ORDER BY is_seed ASC, created_at DESC, id ASC
            """
        ).fetchall()
        return [serialize_vocab_row(r) for r in rows]

    def fetch_kana_items(conn) -> list:
        rows = conn.execute(
            """
            SELECT id, script, category, row_key, group_label, group_desc,
                   char_text, pair_char, romaji, accepted_romaji_json, slot,
                   example_jp, example_romaji, example_vi
            FROM kana_items
            ORDER BY sort_order ASC
            """
        ).fetchall()
        return [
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
        return board

    def fetch_public_stats_and_feed(conn) -> dict:
        users_cnt = conn.execute("SELECT COUNT(*) AS cnt FROM users").fetchone()["cnt"]
        vocab_cnt = conn.execute("SELECT COUNT(*) AS cnt FROM public_vocab").fetchone()["cnt"]
        quiz_cnt = conn.execute("SELECT COUNT(*) AS cnt FROM quiz_attempts").fetchone()["cnt"]
        recent = conn.execute(
            """
            SELECT author_name, score, total, accuracy, quiz_mode, created_at
            FROM quiz_attempts
            ORDER BY id DESC
            LIMIT 8
            """
        ).fetchall()
        return {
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
            return jsonify(
                {
                    **bundle,
                    "todayDate": today_date_str(),
                    "kanaCategories": KANA_CATEGORIES,
                    "kanaRows": KANA_ROWS,
                    "kanaItems": fetch_kana_items(conn),
                    "kanaNotes": KANA_NOTES,
                    "publicVocab": fetch_public_vocab(conn),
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
                "SELECT id FROM users WHERE username = ?", (username,)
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
                    """,
                    (username, display_name, pw_hash, now),
                )
                user_id = cur.lastrowid

                if isinstance(guest_mastered, list) and guest_mastered:
                    for item_id in guest_mastered[:500]:
                        if isinstance(item_id, str) and item_id:
                            conn.execute(
                                "INSERT OR IGNORE INTO user_mastered (user_id, item_id, created_at) VALUES (?, ?, ?)",
                                (user_id, item_id, now),
                            )
                    record_study_activity(conn, user_id, xp_gain=len(guest_mastered[:50]) * 2)

                if isinstance(guest_selected, list):
                    for item_id in guest_selected[:500]:
                        if isinstance(item_id, str) and item_id:
                            conn.execute(
                                "INSERT OR IGNORE INTO user_selected (user_id, item_id) VALUES (?, ?)",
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
                "SELECT * FROM users WHERE username = ?", (username,)
            ).fetchone()
            if not row or not check_password_hash(row["password_hash"], password):
                return jsonify({"error": "Tên đăng nhập hoặc mật khẩu không đúng."}), 401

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

    # ================= PUBLIC VOCABULARY =================
    @application.route("/api/vocab", methods=["GET"])
    def api_list_vocab():
        conn = get_connection()
        try:
            return jsonify({"publicVocab": fetch_public_vocab(conn)})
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
            with conn:
                conn.execute(
                    """
                    INSERT INTO public_vocab (
                        id, kana, kanji, romaji, meaning, topic, example,
                        author_id, author_name, is_seed, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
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
                        now,
                    ),
                )
                record_study_activity(conn, user["id"], xp_gain=15)
                new_badges = evaluate_and_award_badges(conn, user["id"])

            row = conn.execute("SELECT * FROM public_vocab WHERE id = ?", (vocab_id,)).fetchone()
            bundle = fetch_full_user_bundle(conn, user["id"])
            return (
                jsonify(
                    {
                        "item": serialize_vocab_row(row),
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
                        "INSERT OR IGNORE INTO user_mastered (user_id, item_id, created_at) VALUES (?, ?, ?)",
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
                        "INSERT OR IGNORE INTO user_mastered (user_id, item_id, created_at) VALUES (?, ?, ?)",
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
                    "INSERT OR IGNORE INTO user_selected (user_id, item_id) VALUES (?, ?)",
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
                    "INSERT OR IGNORE INTO user_lessons (user_id, lesson_id, completed_at) VALUES (?, ?, ?)",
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
                                    "INSERT OR IGNORE INTO user_mastered (user_id, item_id, created_at) VALUES (?, ?, ?)",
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

    return application


app = create_app()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    debug = os.environ.get("FLASK_DEBUG", "0") == "1"
    print(f"NihonGo (Python Flask) đang chạy tại: http://127.0.0.1:{port}")
    app.run(host="0.0.0.0", port=port, debug=debug)
