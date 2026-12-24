# -*- coding: utf-8 -*-
"""API Học tập: Bootstrap, SRS SM-2, Sổ tay, Tiến độ, Bài học, 4 Kỹ năng, Quiz, Offline Sync, Xếp hạng."""

import re

from flask import Blueprint, jsonify, request

from core.helpers import (
    VALID_SKILLS,
    compute_sm2_schedule,
    evaluate_and_award_badges,
    fetch_core_public_vocab,
    fetch_full_user_bundle,
    fetch_kana_items,
    fetch_public_leaderboard,
    fetch_public_stats_and_feed,
    fetch_vocab_topics,
    get_current_user,
    login_required,
    record_study_activity,
)
from core.database import get_connection, today_date_str, utc_now_iso
from data.curriculum_data import (
    BADGE_DEFINITIONS,
    GRAMMAR_FILL_EXERCISES,
    KANA_NOTES,
    LESSONS_BY_LEVEL,
    SPEAKING_PRACTICE_ITEMS,
)
from data.seed_data import KANA_CATEGORIES, KANA_ROWS

learning_bp = Blueprint("learning", __name__)


@learning_bp.route("/api/bootstrap", methods=["GET"])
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


@learning_bp.route("/api/srs/review", methods=["POST"])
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

@learning_bp.route("/api/notebook", methods=["POST"])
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

@learning_bp.route("/api/notebook/<item_id>", methods=["DELETE"])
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
@learning_bp.route("/api/progress/mastered", methods=["POST"])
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

@learning_bp.route("/api/progress/selected", methods=["PUT"])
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

@learning_bp.route("/api/lessons/<lesson_id>/complete", methods=["POST"])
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

@learning_bp.route("/api/skills/complete", methods=["POST"])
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

@learning_bp.route("/api/settings/reminder", methods=["PUT"])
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

@learning_bp.route("/api/quiz/attempt", methods=["POST"])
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

@learning_bp.route("/api/offline/sync", methods=["POST"])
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

@learning_bp.route("/api/leaderboard", methods=["GET"])
def api_leaderboard():
    conn = get_connection()
    try:
        return jsonify({"leaderboard": fetch_public_leaderboard(conn)})
    finally:
        conn.close()

