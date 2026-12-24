# -*- coding: utf-8 -*-
"""API Chấm phát âm tiếng Nhật bằng Gemini Audio (gemini-2.5-flash)."""

import base64
import json
import os
import re
import urllib.error
import urllib.request

from flask import Blueprint, jsonify, request

speaking_bp = Blueprint("speaking", __name__)


@speaking_bp.route("/api/speaking/evaluate", methods=["POST"])
def api_speaking_evaluate():
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        return jsonify(
            {
                "aiEnabled": False,
                "fallback": True,
                "message": "Chưa cấu hình GEMINI_API_KEY trên máy chủ.",
            }
        )

    target_jp = ""
    target_romaji = ""
    target_vi = ""
    audio_bytes = b""
    mime_type = "audio/webm"

    if request.files and "audio" in request.files:
        audio_file = request.files["audio"]
        audio_bytes = audio_file.read()
        mime_type = (audio_file.mimetype or "audio/webm").split(";")[0].strip() or "audio/webm"
        target_jp = str(request.form.get("targetJp") or "").strip()
        target_romaji = str(request.form.get("targetRomaji") or "").strip()
        target_vi = str(request.form.get("targetVi") or "").strip()
    else:
        data = request.get_json(silent=True) or {}
        b64 = str(data.get("audioBase64") or "").strip()
        if b64:
            try:
                audio_bytes = base64.b64decode(b64)
            except Exception:
                return jsonify({"error": "Dữ liệu âm thanh không hợp lệ."}), 400
        mime_type = str(data.get("mimeType") or "audio/webm").split(";")[0].strip() or "audio/webm"
        target_jp = str(data.get("targetJp") or "").strip()
        target_romaji = str(data.get("targetRomaji") or "").strip()
        target_vi = str(data.get("targetVi") or "").strip()

    if not audio_bytes or len(audio_bytes) < 200:
        return jsonify({"error": "Bản ghi âm quá ngắn hoặc trống. Hãy thử nói lại gần micro hơn."}), 400
    if len(audio_bytes) > 6 * 1024 * 1024:
        return jsonify({"error": "Bản ghi âm vượt quá giới hạn 6 MB."}), 400
    if not target_jp:
        return jsonify({"error": "Thiếu câu mẫu tiếng Nhật để đối chiếu."}), 400

    env_model = os.environ.get("GEMINI_MODEL", "").strip()
    candidate_models = []
    if env_model:
        candidate_models.append(env_model)
    for fallback_m in ("gemini-3.1-flash-lite", "gemini-3-flash-preview", "gemini-flash-latest"):
        if fallback_m not in candidate_models:
            candidate_models.append(fallback_m)

    prompt = (
        "Bạn là giáo viên phát âm tiếng Nhật (JLPT). Hãy nghe đoạn ghi âm của học viên và so sánh "
        f'với câu mẫu tiếng Nhật: "{target_jp}" (Romaji: "{target_romaji}", Nghĩa: "{target_vi}").\n'
        "Đánh giá trung thực: nếu học viên nói im lặng, nói sai từ hoặc nói ngôn ngữ khác thì chấm điểm thấp (< 40).\n"
        "Chỉ trả về JSON hợp lệ theo đúng cấu trúc:\n"
        '{"score": <số nguyên 0-100>, "verdict": "Đúng" | "Gần đúng" | "Cần luyện lại", '
        '"heardJp": "<chữ tiếng Nhật bạn nghe được, hoặc Không rõ>", '
        '"heardRomaji": "<phiên âm romaji bạn nghe được>", '
        '"feedbackVi": "<nhận xét ngắn gọn 1-2 câu bằng tiếng Việt về phát âm, trường âm, âm ngắt っ hoặc cao độ>"}'
    )

    body = {
        "contents": [
            {
                "parts": [
                    {"text": prompt},
                    {
                        "inlineData": {
                            "mimeType": mime_type,
                            "data": base64.b64encode(audio_bytes).decode("ascii"),
                        }
                    },
                ]
            }
        ],
        "generationConfig": {
            "temperature": 0.2,
            "responseMimeType": "application/json",
        },
    }

    payload_bytes = json.dumps(body).encode("utf-8")
    raw_resp = None
    last_err_code = 502
    last_err_body = ""

    for model_name in candidate_models:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={api_key}"
        req = urllib.request.Request(
            url,
            data=payload_bytes,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=25) as resp:
                raw_resp = json.loads(resp.read().decode("utf-8"))
                break
        except urllib.error.HTTPError as exc:
            last_err_code = exc.code
            try:
                last_err_body = exc.read().decode("utf-8", errors="replace")[:300]
            except Exception:
                last_err_body = ""
            if exc.code in (401, 403):
                return jsonify({"error": "GEMINI_API_KEY không hợp lệ hoặc chưa được cấp quyền."}), 502
            if exc.code == 429:
                return jsonify({"error": "GEMINI_API_KEY tạm hết hạn mức (rate limit). Hãy thử lại sau ít phút."}), 429
            if exc.code in (404, 503):
                continue
            return jsonify({"error": f"Lỗi Gemini API ({exc.code}).", "detail": last_err_body}), 502
        except Exception:
            return jsonify({"error": "Không thể kết nối tới Gemini API. Vui lòng thử lại."}), 502

    if raw_resp is None:
        return jsonify({"error": f"Lỗi Gemini API ({last_err_code}).", "detail": last_err_body}), 502

    try:
        text_out = raw_resp["candidates"][0]["content"]["parts"][0]["text"].strip()
        if text_out.startswith("```"):
            text_out = re.sub(r"^```(?:json)?\s*|\s*```$", "", text_out, flags=re.S).strip()
        parsed = json.loads(text_out)
    except Exception:
        return jsonify({"error": "AI trả về định dạng chưa hợp lệ, vui lòng thử lại."}), 502

    score = max(0, min(100, int(parsed.get("score", 0))))
    verdict = str(parsed.get("verdict") or ("Đúng" if score >= 80 else ("Gần đúng" if score >= 55 else "Cần luyện lại")))
    heard_jp = str(parsed.get("heardJp") or "Không rõ")
    heard_romaji = str(parsed.get("heardRomaji") or "")
    feedback_vi = str(parsed.get("feedbackVi") or "Hãy nghe lại giọng mẫu và thử đọc chậm theo nhịp.")

    return jsonify(
        {
            "aiEnabled": True,
            "score": score,
            "verdict": verdict,
            "heardJp": heard_jp,
            "heardRomaji": heard_romaji,
            "feedbackVi": feedback_vi,
        }
    )

