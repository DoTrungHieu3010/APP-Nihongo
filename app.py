# -*- coding: utf-8 -*-
"""
Điểm khởi chạy chính của máy chủ Python Flask cho ứng dụng học Tiếng Nhật (NihonGo).

Cấu trúc thư mục đã tách gọn theo chức năng:
- core/helpers.py    : Cache RAM, SM-2 SRS, phân quyền, XP/Streak/Huy hiệu, serializers
- routes/auth.py     : Đăng ký, Đăng nhập, Đăng xuất
- routes/vocab.py    : Kho từ công khai (phân trang RAM), đóng góp, báo cáo vi phạm
- routes/learning.py : Bootstrap, SRS, Sổ tay, Tiến độ, Bài học, 4 Kỹ năng, Quiz, Offline Sync, Xếp hạng
- routes/speaking.py : Chấm phát âm tiếng Nhật bằng Gemini Audio AI
- routes/admin.py    : Trang quản trị (/admin) và toàn bộ API quản trị (/api/admin/*)
"""

import gzip
import os

from flask import Flask, render_template, request, send_from_directory

from core.database import init_db
from core.helpers import _load_or_create_secret_key
from routes.admin import admin_bp
from routes.auth import auth_bp
from routes.learning import learning_bp
from routes.speaking import speaking_bp
from routes.vocab import vocab_bp


def create_app() -> Flask:
    init_db()

    application = Flask(__name__, template_folder="templates", static_folder="static")
    application.secret_key = _load_or_create_secret_key()
    application.config.update(
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        JSON_AS_ASCII=False,
    )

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

    @application.route("/")
    def index():
        return render_template("index.html")

    @application.route("/sw.js")
    def service_worker():
        resp = send_from_directory(application.static_folder, "sw.js")
        resp.headers["Service-Worker-Allowed"] = "/"
        resp.headers["Cache-Control"] = "no-cache"
        return resp

    @application.route("/favicon.ico")
    def favicon():
        return "", 204

    # Đăng ký các nhóm chức năng (Blueprints)
    application.register_blueprint(auth_bp)
    application.register_blueprint(vocab_bp)
    application.register_blueprint(learning_bp)
    application.register_blueprint(speaking_bp)
    application.register_blueprint(admin_bp)

    return application


app = create_app()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    debug = os.environ.get("FLASK_DEBUG", "0") == "1"
    print(f"NihonGo (Python Flask) đang chạy tại: http://127.0.0.1:{port}")
    app.run(host="0.0.0.0", port=port, debug=debug)
