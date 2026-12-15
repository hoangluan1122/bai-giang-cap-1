"""Test vàng: bài mẫu 13 slide/35 phút, luật cứng, luồng demo, xuất PPTX."""
import io

from PIL import Image
from pptx import Presentation

from app.schemas import Layout, LessonPlan
from app.services import load_sample_plan


def _png_bytes(color=(120, 200, 120)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (600, 800), color).save(buf, format="PNG")
    return buf.getvalue()


def test_sample_lesson_is_golden():
    plan = load_sample_plan()
    assert len(plan.slides) == 13
    assert sum(s.minutes for s in plan.slides) == 35
    assert plan.duration_min == 35
    layouts = {s.layout for s in plan.slides}
    assert layouts == set(Layout)  # đủ 12 loại bố cục
    for s in plan.slides:
        assert s.teacher_question and s.expected_answer and s.teacher_script
        assert s.class_organization and s.support_weak and s.challenge_strong
        assert s.source_refs


def test_hard_rules_reject_wrong_minutes():
    data = load_sample_plan().model_dump(mode="json")
    data["slides"][0]["minutes"] = 5
    try:
        LessonPlan.model_validate(data)
        raise AssertionError("Phải bị luật cứng chặn vì tổng phút sai")
    except Exception as e:
        assert "35" in str(e)


def test_health_and_sample(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["ai_mode"] == "demo"  # test không có khóa Gemini
    r = client.get("/api/sample-lesson")
    assert r.status_code == 200
    assert len(r.json()["slides"]) == 13


def test_demo_flow_upload_extract_plan_export(client):
    r = client.post("/api/lessons", json={
        "title": "Bài 3: Yêu lao động", "grade": 4, "subject": "Đạo đức",
        "book_series": "Kết nối tri thức", "duration_min": 35})
    assert r.status_code == 201, r.text
    lesson_id = r.json()["id"]

    files = [("files", ("trang-1.png", _png_bytes(), "image/png")),
             ("files", ("trang-2.png", _png_bytes((200, 180, 120)), "image/png"))]
    r = client.post(f"/api/lessons/{lesson_id}/pages", files=files)
    assert r.status_code == 200, r.text
    assert r.json()["total_pages"] == 2

    r = client.post(f"/api/lessons/{lesson_id}/extract")
    assert r.status_code == 200, r.text
    ext = r.json()["extraction"]
    assert ext["is_demo"] is True and "DEMO" in ext["text"]

    r = client.put(f"/api/lessons/{lesson_id}/extraction", json={
        "text": "Lao động giúp cuộc sống tốt đẹp hơn. Em làm việc vừa sức.",
        "key_points": ["Lao động đáng quý", "Làm việc vừa sức, an toàn"]})
    assert r.status_code == 200, r.text

    r = client.post(f"/api/lessons/{lesson_id}/plan")
    assert r.status_code == 200, r.text
    plan = r.json()["plan"]
    assert plan["is_demo"] is True
    assert 11 <= len(plan["slides"]) <= 13
    assert sum(s["minutes"] for s in plan["slides"]) == 35

    # sửa dàn ý sai tổng phút phải bị chặn bằng thông báo tiếng Việt
    bad = [dict(s) for s in plan["slides"]]
    bad[0]["minutes"] = 9
    r = client.put(f"/api/lessons/{lesson_id}/plan",
                   json={"slides": bad, "theme": "vuon-xanh"})
    assert r.status_code == 422
    assert "phút" in r.json()["detail"]

    r = client.post(f"/api/lessons/{lesson_id}/export/pptx",
                    json={"theme": "bien-troi"})
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.presentationml")
    prs = Presentation(io.BytesIO(r.content))
    assert len(prs.slides._sldIdLst) == len(plan["slides"])
    assert abs(prs.slide_width / prs.slide_height - 16 / 9) < 0.01
    notes = prs.slides[7].notes_slide.notes_text_frame.text
    assert "Đáp án dự kiến" in notes and "Lời dẫn" in notes


def test_upload_rejects_bad_type_and_too_many(client):
    r = client.post("/api/lessons", json={
        "title": "Bài thử", "grade": 2, "subject": "Toán", "duration_min": 35})
    lesson_id = r.json()["id"]
    r = client.post(f"/api/lessons/{lesson_id}/pages",
                    files=[("files", ("x.txt", b"hello", "text/plain"))])
    assert r.status_code == 422
    many = [("files", (f"p{i}.png", _png_bytes(), "image/png")) for i in range(7)]
    r = client.post(f"/api/lessons/{lesson_id}/pages", files=many)
    assert r.status_code == 422


def test_upload_rejects_fake_image_without_saving_batch(client):
    r = client.post("/api/lessons", json={
        "title": "Bài thử 3", "grade": 2, "subject": "Toán", "duration_min": 35})
    lesson_id = r.json()["id"]
    files = [("files", ("that.png", _png_bytes(), "image/png")),
             ("files", ("gia.png", b"not an image", "image/png"))]
    r = client.post(f"/api/lessons/{lesson_id}/pages", files=files)
    assert r.status_code == 422
    assert "gia.png" in r.json()["detail"]
    assert client.get(f"/api/lessons/{lesson_id}").json()["pages"] == []  # không lưu dở dang
    # ảnh PNG thật khai báo nhầm là JPEG: lưu theo định dạng thật
    r = client.post(f"/api/lessons/{lesson_id}/pages",
                    files=[("files", ("a.jpg", _png_bytes(), "image/jpeg"))])
    assert r.status_code == 200, r.text
    assert r.json()["pages"][0]["stored_name"].endswith(".png")


def test_extract_requires_two_pages(client):
    r = client.post("/api/lessons", json={
        "title": "Bài thử 2", "grade": 3, "subject": "Tiếng Việt", "duration_min": 35})
    lesson_id = r.json()["id"]
    r = client.post(f"/api/lessons/{lesson_id}/extract")
    assert r.status_code == 422
    assert "ít nhất 2 trang" in r.json()["detail"]


def test_no_api_key_is_clearly_demo(client):
    assert client.get("/health").json()["note"].startswith("Chưa có GEMINI_API_KEY")
    lesson_id = client.post("/api/lessons", json={
        "title": "Bài demo", "grade": 1, "subject": "Toán", "duration_min": 35}).json()["id"]
    client.post(f"/api/lessons/{lesson_id}/pages", files=[
        ("files", (f"p{i}.png", _png_bytes(), "image/png")) for i in range(2)])
    ext = client.post(f"/api/lessons/{lesson_id}/extract").json()
    assert ext["ai_mode"] == "demo" and ext["extraction"]["text"].startswith("[DEMO]")
    assert ext["extraction"]["confidence"] == "thap"  # không giả vờ đã đọc ảnh
    plan = client.post(f"/api/lessons/{lesson_id}/plan").json()["plan"]
    assert plan["is_demo"] and "demo" in plan["demo_note"].lower()
    assert {s["layout"] for s in plan["slides"]} == set(Layout)


def _saved_lesson(client) -> str:
    lesson_id = client.post("/api/lessons", json={
        "title": "Bài 3: Yêu lao động", "grade": 4, "subject": "Đạo đức", "duration_min": 35}).json()["id"]
    return lesson_id


def test_missing_required_field_is_rejected_in_vietnamese(client):
    lesson_id = _saved_lesson(client)
    slides = load_sample_plan().model_dump(mode="json")["slides"]
    slides[2]["expected_answer"] = ""
    r = client.put(f"/api/lessons/{lesson_id}/plan", json={"slides": slides, "theme": "vuon-xanh"})
    assert r.status_code == 422
    assert "đáp án dự kiến đang để trống" in r.json()["detail"]


def test_text_budget_blocks_overflowing_slides(client):
    lesson_id = _saved_lesson(client)
    slides = load_sample_plan().model_dump(mode="json")["slides"]
    slides[2]["slide_content"]["bullets"] = ["Ý rất dài " * 10, "Hai", "Ba"]
    r = client.put(f"/api/lessons/{lesson_id}/plan", json={"slides": slides, "theme": "vuon-xanh"})
    assert r.status_code == 422 and "quá dài (100 ký tự, tối đa 60)" in r.json()["detail"]
    slides = load_sample_plan().model_dump(mode="json")["slides"]
    slides[2]["slide_content"]["bullets"] += ["Một ý thứ tư"]  # Mục tiêu chỉ có 3 khung
    r = client.put(f"/api/lessons/{lesson_id}/plan", json={"slides": slides, "theme": "vuon-xanh"})
    assert r.status_code == 422 and "tối đa 3 ý" in r.json()["detail"]


def test_missing_layout_is_rejected():
    data = load_sample_plan().model_dump(mode="json")
    data["slides"][8]["layout"] = "explore"  # mất bố cục thảo luận cặp
    try:
        LessonPlan.model_validate(data)
        raise AssertionError("Thiếu bố cục phải bị chặn")
    except Exception as e:
        assert "Thiếu bố cục: Thảo luận cặp" in str(e)


def test_pptx_export_golden_sample_full_check(tmp_path):
    from app.pptx_export import export_pptx
    pages = []
    for i in range(2):
        p = tmp_path / f"trang-{i}.png"
        p.write_bytes(_png_bytes((40 * i, 120, 160)))
        pages.append(p)
    overflow: list[str] = []
    for theme in ("vuon-xanh", "bien-troi", "nang-am"):
        out = export_pptx(load_sample_plan(), theme, pages, tmp_path / f"{theme}.pptx", overflow)
        prs = Presentation(str(out))  # mở lại được
        assert len(prs.slides) == 13
        assert abs(prs.slide_width / prs.slide_height - 16 / 9) < 0.01
    assert overflow == []  # không khung chữ nào tràn kể cả sau khi thu nhỏ
    plan = load_sample_plan()
    for slide, spec in zip(prs.slides, plan.slides):
        notes = slide.notes_slide.notes_text_frame.text
        for label in ("Mục đích:", "Thời lượng:", "Câu hỏi giáo viên hỏi:", "Đáp án dự kiến:",
                      "Lời dẫn/chuyển ý:", "Tổ chức lớp:", "Hỗ trợ học sinh yếu:",
                      "Thử thách học sinh khá:", "Nguồn ý từ trang sách:"):
            assert label in notes, (spec.id, label)
        assert spec.teacher_question in notes and spec.expected_answer in notes
        pictures = [sh for sh in slide.shapes if sh.shape_type == 13]
        assert bool(pictures) == (spec.layout == Layout.observe)  # ảnh chỉ ở slide quan sát (bài mẫu không ghi “Trang N”)
        has_reveal = slide.element.find(
            "{http://schemas.openxmlformats.org/presentationml/2006/main}timing") is not None
        assert has_reveal == (spec.layout in (Layout.practice, Layout.quiz))
    practice = prs.slides[7].notes_slide.notes_text_frame.text
    assert "Lựa chọn đúng: A, C" in practice


def test_long_ai_text_is_shrunk_not_overflowing(tmp_path):
    from app.pptx_export import export_pptx
    plan = load_sample_plan()
    s = plan.slides[4]  # khám phá: 4 ý, mỗi ý sát trần 60 ký tự
    s.slide_content.bullets = ["Lao động tạo ra của cải vật chất và tinh thần cho mọi người"] * 4
    s.slide_content.question = "Vì sao mọi công việc chân chính đều đáng quý? Em hãy nêu một ví dụ ở trường hoặc ở nhà."
    overflow: list[str] = []
    export_pptx(plan, "vuon-xanh", [], tmp_path / "dai.pptx", overflow)
    assert overflow == []
