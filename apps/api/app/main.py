"""FastAPI: API hệ thống tạo bài giảng cấp 1 từ trang sách (MVP local).

Chạy: uvicorn app.main:app --reload --port 8000  (trong thư mục apps/api)
Job AI chạy đồng bộ/eager ở MVP local; cấu trúc sẵn sàng chuyển Celery
(xem docs/kien-truc.md).
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import re
import unicodedata
import uuid
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from PIL import Image
from pydantic import ValidationError

from . import db, services
from .pptx_export import export_pptx
from .schemas import (
    THEMES, ExportRequest, Extraction, ExtractionUpdate, LessonCreate,
    LessonPlan, PlanUpdate, vi_error,
)

from contextlib import asynccontextmanager


@asynccontextmanager
async def _lifespan(_app):
    db.init_db()
    yield


app = FastAPI(title="Bài giảng cấp 1 từ trang sách", version="0.1.0", lifespan=_lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.environ.get(
        "CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000").split(","),
    allow_methods=["*"], allow_headers=["*"],
)

MAX_PAGES = 6
MIN_PAGES = 2
MAX_FILE_BYTES = 10 * 1024 * 1024
ALLOWED_TYPES = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}
IMAGE_FORMATS = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}  # định dạng Pillow → MIME



@app.exception_handler(RequestValidationError)
async def _validation_handler(_, exc: RequestValidationError):
    msgs = [vi_error(err) for err in exc.errors()]
    return JSONResponse(status_code=422,
                        content={"detail": "Dữ liệu chưa hợp lệ: " + "; ".join(msgs) + "."})


def _get_lesson_or_404(lesson_id: str) -> dict:
    lesson = db.get_lesson(lesson_id)
    if lesson is None:
        raise HTTPException(404, "Không tìm thấy bài giảng này.")
    return lesson


def _slugify(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    text = re.sub(r"[^a-zA-Z0-9]+", "-", text).strip("-").lower()
    return text or "bai-giang"


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "ai_mode": services.ai_mode(),
            "gemini_model": services.GEMINI_MODEL if services.ai_mode() == "gemini" else None,
            "note": None if services.ai_mode() == "gemini"
                    else "Chưa có GEMINI_API_KEY: hệ thống chạy chế độ demo."}


@app.get("/api/themes")
def themes() -> dict:
    return {"themes": [{"id": k, "label": v["label"]} for k, v in THEMES.items()]}


@app.get("/api/sample-lesson")
def sample_lesson() -> dict:
    return services.load_sample_plan().model_dump(mode="json")


@app.post("/api/lessons", status_code=201)
def create_lesson(body: LessonCreate) -> dict:
    return db.create_lesson(body.model_dump())


@app.get("/api/lessons/{lesson_id}")
def get_lesson(lesson_id: str) -> dict:
    return _get_lesson_or_404(lesson_id)


@app.post("/api/lessons/{lesson_id}/pages")
async def upload_pages(lesson_id: str, files: list[UploadFile] = File(...)) -> dict:
    lesson = _get_lesson_or_404(lesson_id)
    if len(lesson["pages"]) + len(files) > MAX_PAGES:
        raise HTTPException(422, f"Mỗi bài tải tối đa {MAX_PAGES} trang sách.")
    checked = []  # kiểm tra cả lô trước khi lưu để một file hỏng không để lại lô dở dang
    for f in files:
        if f.content_type not in ALLOWED_TYPES:
            raise HTTPException(422, f"File “{f.filename}” không phải ảnh JPG/PNG/WebP.")
        raw = await f.read()
        if len(raw) > MAX_FILE_BYTES:
            raise HTTPException(422, f"File “{f.filename}” vượt quá 10 MB.")
        if not raw:
            raise HTTPException(422, f"File “{f.filename}” rỗng.")
        # Tin nội dung file, không tin content_type trình duyệt gửi.
        try:
            with Image.open(io.BytesIO(raw)) as img:
                fmt = img.format
                img.verify()
        except Exception:
            fmt = None
        content_type = IMAGE_FORMATS.get(fmt or "")
        if content_type is None:
            raise HTTPException(422, f"File “{f.filename}” không phải ảnh JPG/PNG/WebP hợp lệ.")
        checked.append((f.filename, raw, content_type))
    saved = []
    for filename, raw, content_type in checked:
        stored = f"{lesson_id}-{uuid.uuid4().hex[:10]}{ALLOWED_TYPES[content_type]}"
        (db.UPLOAD_DIR / stored).write_bytes(raw)
        saved.append(db.add_page(
            lesson_id, Path(filename or "trang-sach").name, stored,
            content_type, len(raw), hashlib.sha256(raw).hexdigest()))
    db.update_lesson(lesson_id, status="uploaded")
    return {"pages": saved, "total_pages": len(lesson["pages"]) + len(saved)}


@app.get("/api/lessons/{lesson_id}/pages/{stored_name}")
def page_image(lesson_id: str, stored_name: str):
    lesson = _get_lesson_or_404(lesson_id)
    if stored_name not in {p["stored_name"] for p in lesson["pages"]}:
        raise HTTPException(404, "Không tìm thấy ảnh trang sách này.")
    path = db.UPLOAD_DIR / stored_name
    if not path.exists():
        raise HTTPException(404, "Ảnh trang sách đã bị xóa khỏi máy chủ.")
    return FileResponse(path)


@app.post("/api/lessons/{lesson_id}/extract")
def extract(lesson_id: str) -> dict:
    lesson = _get_lesson_or_404(lesson_id)
    if len(lesson["pages"]) < MIN_PAGES:
        raise HTTPException(422, f"Cần tải ít nhất {MIN_PAGES} trang sách trước khi đọc.")
    page_files = []
    missing = 0
    for p in lesson["pages"]:
        path = db.UPLOAD_DIR / p["stored_name"]
        if path.exists():
            page_files.append((path.read_bytes(), p["content_type"]))
        else:
            missing += 1
    if missing:
        raise HTTPException(422, f"{missing} ảnh trang sách đã mất trên máy chủ. Hãy tạo bài mới và tải lại ảnh.")
    usage = services.new_usage()
    try:
        extraction, usage = services.extract_pages(lesson, page_files, usage)
    except services.GeminiError as e:
        _ai_failed(lesson_id, "extract", e, usage)
    db.update_lesson(lesson_id, status="extracted",
                     extraction_json=json.dumps(extraction.model_dump(mode="json"), ensure_ascii=False))
    db.record_job(lesson_id, "extract", "done", extraction.is_demo)
    _record_usage(lesson_id, "extract", extraction.is_demo, usage)
    return {"extraction": extraction.model_dump(mode="json"), "ai_mode": services.ai_mode(),
            "usage": usage}


def _record_usage(lesson_id: str, stage: str, is_demo: bool, usage: dict) -> None:
    if is_demo or not usage.get("calls"):
        return
    db.record_usage(lesson_id, stage, services.GEMINI_MODEL, usage["input_tokens"],
                    usage["output_tokens"], usage["calls"], usage.get("cost_usd"))


def _ai_failed(lesson_id: str, stage: str, e: services.GeminiError, usage: dict):
    """Ghi job lỗi + token đã tốn, rồi trả lỗi tiếng Việt (không báo thành công giả)."""
    db.record_job(lesson_id, stage, "failed", False, str(e))
    _record_usage(lesson_id, stage, False, e.usage or usage)
    raise HTTPException(502, str(e)) from e


@app.put("/api/lessons/{lesson_id}/extraction")
def update_extraction(lesson_id: str, body: ExtractionUpdate) -> dict:
    lesson = _get_lesson_or_404(lesson_id)
    current = Extraction.model_validate(lesson["extraction"]) if lesson.get("extraction") else Extraction()
    current.text = body.text
    for field in ("key_points", "picture_descriptions", "exercises", "questions_in_book",
                  "hard_words", "needs_review"):
        value = getattr(body, field)
        if value is not None:
            setattr(current, field, [v.strip() for v in value if v.strip()])
    db.update_lesson(lesson_id, status="extracted",
                     extraction_json=json.dumps(current.model_dump(mode="json"), ensure_ascii=False))
    return {"extraction": current.model_dump(mode="json")}


@app.post("/api/lessons/{lesson_id}/plan")
def create_plan(lesson_id: str) -> dict:
    lesson = _get_lesson_or_404(lesson_id)
    if not lesson.get("extraction"):
        raise HTTPException(422, "Chưa có nội dung trang sách. Hãy tải trang và đọc/sửa nội dung trước.")
    extraction = Extraction.model_validate(lesson["extraction"])
    if not extraction.is_demo and not extraction.text.strip():
        raise HTTPException(422, "Nội dung trang sách đang trống. Hãy nhập hoặc đọc lại trang sách trước.")
    usage = services.new_usage()
    try:
        plan, usage = services.plan_lesson(lesson, extraction, usage)
    except services.GeminiError as e:
        _ai_failed(lesson_id, "plan", e, usage)
    db.update_lesson(lesson_id, status="planned",
                     plan_json=json.dumps(plan.model_dump(mode="json"), ensure_ascii=False))
    db.record_job(lesson_id, "plan", "done", plan.is_demo)
    _record_usage(lesson_id, "plan", plan.is_demo, usage)
    return {"plan": plan.model_dump(mode="json"), "ai_mode": services.ai_mode(), "usage": usage}


@app.put("/api/lessons/{lesson_id}/plan")
def update_plan(lesson_id: str, body: PlanUpdate) -> dict:
    lesson = _get_lesson_or_404(lesson_id)
    if body.theme not in THEMES:
        raise HTTPException(422, f"Tông màu “{body.theme}” không hợp lệ.")
    base = lesson.get("plan") or {}
    try:
        plan = LessonPlan(
            title=base.get("title", lesson["title"]), grade=lesson["grade"],
            subject=lesson["subject"], book_series=lesson.get("book_series", ""),
            duration_min=lesson["duration_min"], is_demo=base.get("is_demo", False),
            demo_note=base.get("demo_note", ""), review_notes=base.get("review_notes", []),
            slides=body.slides)
    except ValidationError as e:
        msgs = "; ".join(vi_error(err) for err in e.errors())
        raise HTTPException(422, f"Dàn ý chưa hợp lệ: {msgs}") from e
    db.update_lesson(lesson_id, status="planned", theme=body.theme,
                     plan_json=json.dumps(plan.model_dump(mode="json"), ensure_ascii=False))
    return {"plan": plan.model_dump(mode="json"), "theme": body.theme}


@app.post("/api/lessons/{lesson_id}/export/pptx")
def export(lesson_id: str, body: ExportRequest | None = None) -> FileResponse:
    lesson = _get_lesson_or_404(lesson_id)
    if not lesson.get("plan"):
        raise HTTPException(422, "Chưa có dàn ý. Hãy tạo dàn ý trước khi xuất PowerPoint.")
    theme = (body.theme if body else None) or lesson.get("theme") or "vuon-xanh"
    if theme not in THEMES:
        raise HTTPException(422, f"Tông màu “{theme}” không hợp lệ.")
    try:
        plan = LessonPlan.model_validate(lesson["plan"])
    except ValidationError as e:
        msgs = "; ".join(vi_error(err) for err in e.errors())
        raise HTTPException(422, f"Dàn ý đã lưu chưa đạt luật kiểm định: {msgs}. Hãy sửa ở bước 3.") from e
    page_images = [db.UPLOAD_DIR / p["stored_name"] for p in lesson["pages"]
                   if (db.UPLOAD_DIR / p["stored_name"]).exists()]
    filename = f"{_slugify(plan.title)}.pptx"
    out = db.EXPORT_DIR / f"{lesson_id}-{filename}"
    export_pptx(plan, theme, page_images, out)
    db.record_export(lesson_id, filename, out.stat().st_size)
    db.update_lesson(lesson_id, status="exported", theme=theme)
    return FileResponse(
        out, filename=filename,
        media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation")
