"""Luồng Gemini với phản hồi giả lập ở tầng HTTP: không tốn lượt gọi, không cần mạng.

Kiểm: JSON lỗi thì thử lại có giới hạn, lỗi HTTP báo tiếng Việt không lộ khóa,
dàn ý thiếu ý thì AI được yêu cầu sửa đúng slide thiếu, token được ghi sổ.
"""
import io
import json
import sqlite3

import httpx
import pytest
from PIL import Image

from app import db, services
from app.services import load_sample_plan

FAKE_KEY = "khoa-gia-de-test-123"


def _png() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (400, 600), (200, 220, 200)).save(buf, format="PNG")
    return buf.getvalue()


def _reply(payload, tokens=(100, 50)) -> httpx.Response:
    text = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)
    return httpx.Response(200, json={
        "candidates": [{"content": {"parts": [{"text": text}]}, "finishReason": "STOP"}],
        "usageMetadata": {"promptTokenCount": tokens[0], "candidatesTokenCount": tokens[1]},
    })


class FakeGemini:
    """Trả lần lượt các phản hồi đã xếp; ghi lại prompt mỗi lần gọi."""

    def __init__(self, *responses):
        self.responses = list(responses)
        self.prompts: list[str] = []
        self.bodies: list[dict] = []

    def __call__(self, url, headers=None, json=None, **_):
        assert headers["x-goog-api-key"] == FAKE_KEY
        self.bodies.append(json)
        self.prompts.append(json["contents"][0]["parts"][0]["text"])
        return self.responses.pop(0)


@pytest.fixture
def gemini(monkeypatch):
    monkeypatch.setattr(services, "GEMINI_API_KEY", FAKE_KEY)
    monkeypatch.setattr(services, "RETRY_SLEEP", 0)

    def install(*responses):
        fake = FakeGemini(*responses)
        monkeypatch.setattr(services.httpx, "post", fake)
        return fake
    return install


EXTRACTION = {
    "page_title": "Bài 3: Yêu lao động", "text": "[Trang 1]\nLao động tạo ra của cải.",
    "key_points": ["Lao động tạo ra của cải (Trang 1)"], "picture_descriptions": [],
    "exercises": [], "questions_in_book": [], "hard_words": [],
    "needs_review": ["Trang 2: góc dưới bị mờ"], "confidence": "trung_binh",
}


def _ai_plan() -> dict:
    """Dàn ý hợp lệ dạng AI trả về: lấy từ bài mẫu vàng, nguồn ghi đúng quy ước."""
    data = load_sample_plan().model_dump(mode="json")
    for s in data["slides"]:
        s["source_refs"] = ["Trang 1: ý chính của bài"]
    return {"review_notes": [], "slides": data["slides"]}


def _lesson(client, pages=2) -> str:
    r = client.post("/api/lessons", json={
        "title": "Bài 3: Yêu lao động", "grade": 4, "subject": "Đạo đức", "duration_min": 35})
    lesson_id = r.json()["id"]
    files = [("files", (f"t{i}.png", _png(), "image/png")) for i in range(pages)]
    assert client.post(f"/api/lessons/{lesson_id}/pages", files=files).status_code == 200
    return lesson_id


def _ledger(lesson_id):
    with sqlite3.connect(db.DB_PATH) as conn:
        return conn.execute(
            "SELECT stage, input_tokens, output_tokens, calls FROM usage_ledger WHERE lesson_id=?",
            (lesson_id,)).fetchall()


def test_extract_retries_bad_json_then_succeeds(client, gemini):
    fake = gemini(_reply("{chưa phải json"), _reply(EXTRACTION))
    lesson_id = _lesson(client)
    r = client.post(f"/api/lessons/{lesson_id}/extract")
    assert r.status_code == 200, r.text
    ext = r.json()["extraction"]
    assert ext["is_demo"] is False and ext["confidence"] == "trung_binh"
    assert ext["needs_review"] == ["Trang 2: góc dưới bị mờ"]
    assert len(fake.prompts) == 2 and "CHƯA HỢP LỆ" in fake.prompts[1]
    # ảnh được gửi kèm, đã chuẩn hóa sang JPEG; có responseSchema
    parts = fake.bodies[0]["contents"][0]["parts"]
    assert [p["inline_data"]["mime_type"] for p in parts[1:]] == ["image/jpeg", "image/jpeg"]
    assert fake.bodies[0]["generationConfig"]["responseSchema"]["required"]
    assert _ledger(lesson_id) == [("extract", 200, 100, 2)]


def test_extract_gives_up_after_limit_with_vietnamese_error(client, gemini):
    gemini(*[_reply('{"text": 5}') for _ in range(services.JSON_ATTEMPTS)])
    lesson_id = _lesson(client)
    r = client.post(f"/api/lessons/{lesson_id}/extract")
    assert r.status_code == 502
    assert f"sau {services.JSON_ATTEMPTS} lần thử" in r.json()["detail"]
    assert _ledger(lesson_id)[0][3] == services.JSON_ATTEMPTS  # token đã tốn vẫn được ghi sổ
    assert client.get(f"/api/lessons/{lesson_id}").json()["status"] == "uploaded"  # không báo thành công giả


def test_low_confidence_requires_review_notes(client, gemini):
    bad = dict(EXTRACTION, confidence="thap", needs_review=[])
    gemini(_reply(bad), _reply(dict(EXTRACTION, confidence="thap")))
    lesson_id = _lesson(client)
    r = client.post(f"/api/lessons/{lesson_id}/extract")
    assert r.status_code == 200 and r.json()["extraction"]["needs_review"]


def test_http_errors_are_vietnamese_and_hide_key(client, gemini):
    gemini(httpx.Response(403, json={"error": {"message": f"bad key {FAKE_KEY}"}}))
    lesson_id = _lesson(client)
    r = client.post(f"/api/lessons/{lesson_id}/extract")
    assert r.status_code == 502
    assert "GEMINI_API_KEY không hợp lệ" in r.json()["detail"]
    assert FAKE_KEY not in r.text


def test_overload_is_retried(client, gemini):
    fake = gemini(httpx.Response(503, json={}), _reply(EXTRACTION))
    lesson_id = _lesson(client)
    assert client.post(f"/api/lessons/{lesson_id}/extract").status_code == 200
    assert len(fake.bodies) == 2


def _extracted_lesson(client, gemini_fixture) -> str:
    gemini_fixture(_reply(EXTRACTION))
    lesson_id = _lesson(client)
    assert client.post(f"/api/lessons/{lesson_id}/extract").status_code == 200
    return lesson_id


def test_plan_ok_first_time(client, gemini):
    lesson_id = _extracted_lesson(client, gemini)
    fake = gemini(_reply(_ai_plan()))
    r = client.post(f"/api/lessons/{lesson_id}/plan")
    assert r.status_code == 200, r.text
    plan = r.json()["plan"]
    assert plan["is_demo"] is False and len(plan["slides"]) == 13
    assert sum(s["minutes"] for s in plan["slides"]) == 35
    assert plan["review_notes"] == ["Trang 2: góc dưới bị mờ"]  # chỗ đọc chưa chắc được nhắc lại
    assert "Trang 2: góc dưới bị mờ" in fake.prompts[0] and "[Trang 1]" in fake.prompts[0]


def test_plan_missing_field_asks_ai_to_fill_only_that_slide(client, gemini):
    lesson_id = _extracted_lesson(client, gemini)
    broken = _ai_plan()
    good_s05 = dict(broken["slides"][4])
    broken["slides"][4] = {k: v for k, v in good_s05.items() if k != "teacher_question"}
    broken["slides"][6]["source_refs"] = ["Kiến thức chung"]  # không ghi Trang/Mở rộng
    fixed_s07 = dict(broken["slides"][6], source_refs=["Mở rộng: ví dụ giáo viên tự thêm"])
    fake = gemini(_reply(broken), _reply({"review_notes": [], "slides": [good_s05, fixed_s07]}))
    r = client.post(f"/api/lessons/{lesson_id}/plan")
    assert r.status_code == 200, r.text
    repair = fake.prompts[1]
    assert "CHỈ CÁC SLIDE BỊ LỖI" in repair
    assert "Slide s05: thiếu câu hỏi giáo viên hỏi" in repair
    assert "Slide s07: nguồn ý phải bắt đầu" in repair
    sent = json.loads(repair.split("JSON hiện tại:\n")[1].split("\n\nTrả về")[0])
    assert [s["id"] for s in sent["slides"]] == ["s05", "s07"]  # chỉ gửi đúng phần thiếu
    slides = r.json()["plan"]["slides"]
    assert slides[4]["teacher_question"] == good_s05["teacher_question"]
    assert slides[6]["source_refs"][0].startswith("Mở rộng")


def test_plan_wrong_minutes_is_repaired_as_whole(client, gemini):
    lesson_id = _extracted_lesson(client, gemini)
    broken = _ai_plan()
    broken["slides"][0]["minutes"] = 5
    fake = gemini(_reply(broken), _reply(_ai_plan()))
    r = client.post(f"/api/lessons/{lesson_id}/plan")
    assert r.status_code == 200, r.text
    assert "TOÀN BỘ DÀN Ý" in fake.prompts[1] and "39 phút" in fake.prompts[1]


def test_plan_rejected_after_repair_rounds_never_falls_back_to_template(client, gemini):
    lesson_id = _extracted_lesson(client, gemini)
    broken = _ai_plan()
    broken["slides"] = broken["slides"][:6]  # quá ít slide, thiếu bố cục
    gemini(*[_reply(broken) for _ in range(services.PLAN_REPAIR_ROUNDS + 1)])
    r = client.post(f"/api/lessons/{lesson_id}/plan")
    assert r.status_code == 502
    detail = r.json()["detail"]
    assert "chưa đạt luật cứng" in detail and "11–13 slide" in detail
    assert client.get(f"/api/lessons/{lesson_id}").json()["plan"] is None


def test_env_file_never_overrides_real_environment(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text('GEMINI_MODEL="tu-file"\nBIEN_MOI_TEST=co\n# ghi chú\n', encoding="utf-8")
    monkeypatch.setenv("GEMINI_MODEL", "tu-moi-truong")
    monkeypatch.delenv("BIEN_MOI_TEST", raising=False)
    services._load_env_file(env)
    import os
    assert os.environ["GEMINI_MODEL"] == "tu-moi-truong"
    assert os.environ["BIEN_MOI_TEST"] == "co"
