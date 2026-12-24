# -*- coding: utf-8 -*-
"""API Tài khoản: Đăng ký, Đăng nhập, Đăng xuất."""

from flask import Blueprint, jsonify, request, session
from werkzeug.security import check_password_hash, generate_password_hash

from core.helpers import (
    USERNAME_RE,
    evaluate_and_award_badges,
    fetch_full_user_bundle,
    fetch_public_leaderboard,
    fetch_public_stats_and_feed,
    record_study_activity,
)
from core.database import get_connection, utc_now_iso

auth_bp = Blueprint("auth", __name__)


@auth_bp.route("/api/auth/register", methods=["POST"])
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
        try:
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
        except Exception as exc:
            err_name = type(exc).__name__
            if "UniqueViolation" in err_name or "IntegrityError" in err_name or "unique" in str(exc).lower():
                return jsonify({"error": "Tên đăng nhập này đã được sử dụng."}), 409
            raise

        with conn:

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

@auth_bp.route("/api/auth/login", methods=["POST"])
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

@auth_bp.route("/api/auth/logout", methods=["POST"])
def api_logout():
    session.pop("user_id", None)
    return jsonify({"ok": True})

