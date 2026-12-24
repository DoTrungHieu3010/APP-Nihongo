# -*- coding: utf-8 -*-
"""Trang quản trị (/admin) và toàn bộ API quản trị (/api/admin/*)."""

import csv
import io
import json
import os
import uuid
from datetime import timedelta

from flask import Blueprint, Response, jsonify, render_template, request

from core.helpers import (
    admin_required,
    get_current_user,
    invalidate_vocab_cache,
    log_admin_action,
    serialize_user_row,
    serialize_vocab_row,
)
from core.database import DB_PATH, get_connection, is_postgres, today_date_str, utc_now, utc_now_iso
from data.curriculum_data import LESSONS_BY_LEVEL
from data.seed_data import SAMPLE_VOCAB, build_kana_items

admin_bp = Blueprint("admin", __name__)


@admin_bp.route("/admin")
def admin_page():
    return render_template("admin.html")


@admin_bp.route("/api/admin/overview", methods=["GET"])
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

@admin_bp.route("/api/admin/vocab", methods=["GET"])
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

@admin_bp.route("/api/admin/vocab/<vocab_id>", methods=["PUT"])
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

@admin_bp.route("/api/admin/vocab/bulk-approve", methods=["POST"])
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

@admin_bp.route("/api/admin/vocab/<vocab_id>", methods=["DELETE"])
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

@admin_bp.route("/api/admin/lessons", methods=["GET"])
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

@admin_bp.route("/api/admin/lessons", methods=["POST"])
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

@admin_bp.route("/api/admin/seed-check", methods=["POST"])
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

@admin_bp.route("/api/admin/users", methods=["GET"])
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

@admin_bp.route("/api/admin/users/<int:target_uid>/role", methods=["PUT"])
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

@admin_bp.route("/api/admin/users/<int:target_uid>/lock", methods=["PUT"])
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

@admin_bp.route("/api/admin/reports", methods=["GET"])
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

@admin_bp.route("/api/admin/reports/<int:report_id>/resolve", methods=["POST"])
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

@admin_bp.route("/api/admin/system", methods=["GET"])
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

@admin_bp.route("/api/admin/export", methods=["GET"])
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
