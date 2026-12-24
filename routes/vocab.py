# -*- coding: utf-8 -*-
"""API Từ vựng công khai (phân trang trên RAM, đóng góp, xoá) và Báo cáo vi phạm."""

import uuid

from flask import Blueprint, jsonify, request, session

from core.helpers import (
    cache_get,
    evaluate_and_award_badges,
    fetch_all_approved_vocab_cached,
    fetch_full_user_bundle,
    fetch_public_leaderboard,
    fetch_public_stats_and_feed,
    get_current_user,
    invalidate_vocab_cache,
    log_admin_action,
    login_required,
    record_study_activity,
    serialize_vocab_row,
)
from core.database import get_connection, utc_now_iso

vocab_bp = Blueprint("vocab", __name__)


@vocab_bp.route("/api/vocab", methods=["GET"])
def api_list_vocab():
    q = (request.args.get("q") or "").strip().lower()
    topic = (request.args.get("topic") or "all").strip()
    origin = (request.args.get("origin") or "all").strip()
    try:
        page = max(1, int(request.args.get("page", 1)))
        page_size = min(100, max(8, int(request.args.get("pageSize", 24))))
    except ValueError:
        page, page_size = 1, 24

    # Nếu cache RAM đã sẵn sàng và không cần tra user, không cần mở kết nối DB luôn!
    cached_vocab = cache_get("all_approved_vocab", 300.0)
    uid_mine = None
    if origin == "mine":
        uid_mine = session.get("user_id")
        if not uid_mine:
            return jsonify({"items": [], "publicVocab": [], "total": 0, "page": 1, "pageSize": page_size})

    if cached_vocab is None:
        conn = get_connection()
        try:
            cached_vocab = fetch_all_approved_vocab_cached(conn)
        finally:
            conn.close()

    filtered = []
    for item, blob in cached_vocab["entries"]:
        if topic and topic != "all" and item["topic"] != topic:
            continue
        if origin == "seed" and not item["isSeed"]:
            continue
        if origin == "community" and item["isSeed"]:
            continue
        if origin == "mine" and item["authorId"] != uid_mine:
            continue
        if q and q not in blob:
            continue
        filtered.append(item)

    total = len(filtered)
    start = (page - 1) * page_size
    items = filtered[start : start + page_size]

    return jsonify(
        {
            "items": items,
            "publicVocab": items,
            "total": total,
            "page": page,
            "pageSize": page_size,
            "vocabTopics": cached_vocab["topics"],
            "totalVocabCount": cached_vocab["total"],
        }
    )

@vocab_bp.route("/api/vocab", methods=["POST"])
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

@vocab_bp.route("/api/vocab/<vocab_id>", methods=["DELETE"])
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


@vocab_bp.route("/api/reports", methods=["POST"])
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
