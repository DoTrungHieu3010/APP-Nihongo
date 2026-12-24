# -*- coding: utf-8 -*-
"""
Các hàm dùng chung cho toàn bộ ứng dụng NihonGo:
- Bộ nhớ đệm RAM (cache_get, cache_set, invalidate_vocab_cache)
- Thuật toán SRS SM-2
- Phân quyền & xác thực (get_current_user, login_required, admin_required)
- Ghi nhận XP / Streak / Huy hiệu / Nhật ký Admin
- Truy vấn & serialize dữ liệu người dùng, từ vựng, bảng chữ cái, bảng xếp hạng
"""

import json
import os
import re
import secrets
import time
from datetime import timedelta
from functools import wraps

from flask import jsonify, session

from data.curriculum_data import KANA_NOTES
from core.database import (
    BASE_DIR,
    get_connection,
    today_date_str,
    utc_now,
    utc_now_iso,
    yesterday_date_str,
)

USERNAME_RE = re.compile(r"^[a-zA-Z0-9_]{3,30}$")
VALID_SKILLS = {"listening", "speaking", "reading", "writing"}

# Bộ nhớ đệm nhẹ trong RAM (TTL) giảm truy vấn lặp lên Neon PostgreSQL
_mem_cache = {}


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
    for k in ("all_approved_vocab", "vocab_topics", "vocab_core", "community_stats", "total_vocab_count"):
        _mem_cache.pop(k, None)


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

def fetch_all_approved_vocab_cached(conn) -> dict:
    """Nạp 1 lần toàn bộ kho từ công khai đã duyệt vào RAM (~3-4MB) để tìm kiếm & phân trang < 3ms."""
    cached = cache_get("all_approved_vocab", 300.0)
    if cached is not None:
        return cached

    rows = conn.execute(
        """
        SELECT id, kana, kanji, romaji, meaning, topic, example,
               author_id, author_name, is_seed, status, created_at
        FROM public_vocab
        WHERE status = 'approved'
        ORDER BY is_seed ASC, created_at DESC, id ASC
        """
    ).fetchall()

    entries = []
    by_id = {}
    topic_counts = {}
    core_items = []
    n5_fallback = []

    for r in rows:
        item = serialize_vocab_row(r)
        search_blob = (
            f"{item['kana']} {item['kanji']} {item['romaji']} "
            f"{item['meaning']} {item['authorName']}"
        ).lower()
        entries.append((item, search_blob))
        by_id[item["id"]] = item

        t = item["topic"]
        topic_counts[t] = topic_counts.get(t, 0) + 1

        if (not item["isSeed"] or not item["id"].startswith("jlpt_")) and len(core_items) < 120:
            core_items.append(item)
        elif item["topic"] == "JLPT N5" and len(n5_fallback) < 40:
            n5_fallback.append(item)

    if len(core_items) < 100:
        existing_core = {v["id"] for v in core_items}
        for v in n5_fallback:
            if v["id"] not in existing_core:
                core_items.append(v)

    jlpt_order = ["JLPT N5", "JLPT N4", "JLPT N3", "JLPT N2", "JLPT N1"]
    topics = sorted(
        [{"topic": t, "count": c} for t, c in topic_counts.items()],
        key=lambda x: (
            0 if x["topic"] in jlpt_order else 1,
            jlpt_order.index(x["topic"]) if x["topic"] in jlpt_order else 0,
            x["topic"],
        ),
    )

    bundle = {
        "entries": entries,
        "byId": by_id,
        "topics": topics,
        "total": len(entries),
        "core": core_items,
    }
    return cache_set("all_approved_vocab", bundle)

def fetch_vocab_topics(conn) -> tuple:
    data = fetch_all_approved_vocab_cached(conn)
    return data["topics"], data["total"]

def fetch_core_public_vocab(conn, extra_ids=None) -> list:
    """Trả về bộ từ cốt lõi (~100 từ) + các từ user đang chọn/lưu từ RAM cache."""
    data = fetch_all_approved_vocab_cached(conn)
    result = list(data["core"])
    if not extra_ids:
        return result
    existing = {v["id"] for v in result}
    by_id = data["byId"]
    for iid in extra_ids:
        if iid and iid not in existing and iid in by_id:
            result.append(by_id[iid])
            existing.add(iid)
    return result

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

