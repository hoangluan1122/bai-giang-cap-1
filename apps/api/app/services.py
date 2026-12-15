"""Pipeline AI 4 chặng: trích xuất → soạn dàn ý → nén mặt slide → kiểm định.

- Có GEMINI_API_KEY: gọi Gemini thật qua REST (Vision + JSON theo responseSchema),
  kiểm tra bằng Pydantic, thử lại có giới hạn khi JSON lỗi, và tự yêu cầu AI sửa
  đúng phần thiếu của dàn ý (không bao giờ thay bằng bài khung).
- Không có khóa: chế độ demo xác định, mọi kết quả ghi is_demo=True và demo_note
  rõ ràng — không giả vờ đã đọc trang sách.
- Khóa chỉ đọc từ biến môi trường / file .env ở gốc repo, không bao giờ in ra log.
"""
from __future__ import annotations

import base64
import io
import json
import os
import time
from pathlib import Path
from typing import Callable, TypeVar

import httpx
from PIL import Image
from pydantic import ValidationError

from .schemas import (
    LAYOUT_BULLET_BUDGET, LAYOUT_LABELS_VI, DEFAULT_BULLET_BUDGET, HEADLINE_MAX,
    OPTION_MAX, OPTIONS_MAX, QUESTION_MAX, SOURCE_BOOK_PREFIX, SOURCE_EXTRA_PREFIX,
    TITLE_MAX, Extraction, Layout, LessonPlan, SlideContent, SlideSpec,
    distribute_minutes, expected_slide_range, vi_error,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
SAMPLE_PATH = REPO_ROOT / "packages" / "shared" / "sample-lesson.json"
PROMPT_DIR = Path(__file__).parent / "prompts"


def _load_env_file(path: Path) -> None:
    """Nạp .env ở gốc repo; biến môi trường đã đặt sẵn luôn được ưu tiên."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_env_file(REPO_ROOT / ".env")

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "").strip() or "gemini-3.5-flash"
GEMINI_BASE = "https://generativelanguage.googleapis.com/v1beta"


def _price(name: str) -> float | None:
    try:
        return float(os.environ[name])
    except (KeyError, ValueError):
        return None


# Giá USD / 1 triệu token để ước tính chi phí; để trống thì chỉ ghi token.
PRICE_INPUT_PER_M = _price("GEMINI_PRICE_INPUT_PER_M")
PRICE_OUTPUT_PER_M = _price("GEMINI_PRICE_OUTPUT_PER_M")

HTTP_RETRIES = 3          # lỗi mạng / 429 / 5xx
JSON_ATTEMPTS = 3         # JSON sai cú pháp hoặc sai schema
PLAN_REPAIR_ROUNDS = 3    # số lần yêu cầu AI sửa đúng phần thiếu của dàn ý
RETRY_SLEEP = 2.0         # giây, nhân đôi mỗi lần; test đặt 0
IMAGE_MAX_SIDE = 2048     # thu nhỏ ảnh trước khi gửi: đủ đọc chữ, giảm token và dung lượng


def ai_mode() -> str:
    return "gemini" if GEMINI_API_KEY else "demo"


def load_sample_plan() -> LessonPlan:
    data = json.loads(SAMPLE_PATH.read_text(encoding="utf-8"))
    return LessonPlan.model_validate(data)


def _prompt(name: str, **kw) -> str:
    text = (PROMPT_DIR / name).read_text(encoding="utf-8")
    for k, v in kw.items():
        text = text.replace("{" + k + "}", str(v))
    return text


class GeminiError(RuntimeError):
    """Lỗi gọi AI, thông báo tiếng Việt; mang theo token đã tốn để vẫn ghi sổ."""

    def __init__(self, message: str, usage: dict | None = None):
        super().__init__(message)
        self.usage = usage or {}


def new_usage() -> dict:
    return {"input_tokens": 0, "output_tokens": 0, "calls": 0, "cost_usd": None}


def _add_usage(total: dict, u: dict) -> None:
    total["calls"] += 1
    total["input_tokens"] += u.get("input_tokens") or 0
    total["output_tokens"] += u.get("output_tokens") or 0
    if PRICE_INPUT_PER_M is not None and PRICE_OUTPUT_PER_M is not None:
        total["cost_usd"] = round(total["input_tokens"] / 1e6 * PRICE_INPUT_PER_M
                                  + total["output_tokens"] / 1e6 * PRICE_OUTPUT_PER_M, 6)


def _http_error_vi(resp: httpx.Response) -> str:
    try:
        detail = str(resp.json().get("error", {}).get("message", ""))[:200]
    except Exception:
        detail = ""
    code = resp.status_code
    if code in (401, 403):
        return "Khóa GEMINI_API_KEY không hợp lệ hoặc chưa được bật Gemini API. Kiểm tra lại file .env."
    if code == 404:
        return (f"Model “{GEMINI_MODEL}” không dùng được với khóa này. "
                "Đổi GEMINI_MODEL trong .env (ví dụ gemini-3.5-flash) rồi chạy lại backend.")
    if code == 429:
        return "Đã hết hạn mức gọi Gemini. Đợi vài phút rồi bấm thử lại."
    if code >= 500:
        return "Máy chủ Gemini đang quá tải hoặc lỗi tạm thời. Đợi một lát rồi bấm thử lại."
    return f"Gemini từ chối yêu cầu (lỗi {code}). {detail}".strip()


def _gemini_call(parts: list[dict], schema: dict, max_output_tokens: int,
                 thinking: str | None = None) -> tuple[str, str, dict]:
    """Một lần generateContent (tự thử lại lỗi mạng/429/5xx). Trả (text, finishReason, usage)."""
    body: dict = {
        "contents": [{"role": "user", "parts": parts}],
        "generationConfig": {
            "responseMimeType": "application/json",
            "responseSchema": schema,
            "maxOutputTokens": max_output_tokens,
        },
    }
    if thinking and GEMINI_MODEL.startswith("gemini-3"):
        # Đọc chữ không cần suy luận sâu: mức "low" nhanh hơn rõ và rẻ hơn.
        body["generationConfig"]["thinkingConfig"] = {"thinkingLevel": thinking}
    last_error = "Không gọi được Gemini."
    for attempt in range(HTTP_RETRIES):
        if attempt:
            time.sleep(RETRY_SLEEP * 2 ** (attempt - 1))
        try:
            resp = httpx.post(
                f"{GEMINI_BASE}/models/{GEMINI_MODEL}:generateContent",
                headers={"x-goog-api-key": GEMINI_API_KEY, "Content-Type": "application/json"},
                json=body, timeout=httpx.Timeout(300, connect=20), trust_env=False,
            )
        except httpx.TimeoutException:
            last_error = "Gemini phản hồi quá lâu (quá 5 phút). Hãy thử lại, hoặc bớt số trang ảnh."
            continue
        except httpx.HTTPError:
            last_error = "Không kết nối được tới Gemini. Kiểm tra mạng Internet của máy chủ rồi thử lại."
            continue
        if resp.status_code in (429, 500, 502, 503, 504):
            last_error = _http_error_vi(resp)
            continue
        if resp.status_code != 200:
            raise GeminiError(_http_error_vi(resp))
        data = resp.json()
        meta = data.get("usageMetadata") or {}
        usage = {
            "input_tokens": meta.get("promptTokenCount"),
            # token suy nghĩ cũng tính tiền như token trả lời
            "output_tokens": (meta.get("candidatesTokenCount") or 0) + (meta.get("thoughtsTokenCount") or 0),
        }
        cands = data.get("candidates") or []
        if not cands:
            reason = (data.get("promptFeedback") or {}).get("blockReason") or "không rõ lý do"
            raise GeminiError(f"Gemini từ chối xử lý nội dung này ({reason}).", usage)
        cand = cands[0]
        text = "".join(p.get("text", "") for p in (cand.get("content") or {}).get("parts", [])
                       if not p.get("thought"))
        return text, cand.get("finishReason", ""), usage
    raise GeminiError(last_error)


T = TypeVar("T")


def _gemini_structured(prompt: str, images: list[tuple[bytes, str]] | None, schema: dict,
                       validate: Callable[[dict], T], usage: dict,
                       max_output_tokens: int = 32768, thinking: str | None = None) -> T:
    """Gọi Gemini lấy JSON, kiểm bằng validate(); JSON lỗi thì báo lỗi cho AI và thử lại."""
    image_parts = [{"inline_data": {"mime_type": mime, "data": base64.b64encode(raw).decode()}}
                   for raw, mime in images or []]
    feedback, problem = "", ""
    for _ in range(JSON_ATTEMPTS):
        try:
            text, finish, u = _gemini_call([{"text": prompt + feedback}, *image_parts],
                                           schema, max_output_tokens, thinking)
        except GeminiError as e:
            _add_usage(usage, e.usage) if e.usage else None
            e.usage = usage
            raise
        _add_usage(usage, u)
        try:
            payload = json.loads(text)
            if not isinstance(payload, dict):
                raise ValueError("kết quả không phải một object JSON")
            return validate(payload)
        except json.JSONDecodeError:
            problem = ("JSON bị cắt cụt vì quá dài" if finish == "MAX_TOKENS"
                       else "JSON sai cú pháp")
        except ValidationError as e:
            problem = "; ".join(vi_error(err) for err in e.errors()[:12])
        except ValueError as e:
            problem = str(e)
        feedback = (f"\n\nLẦN TRẢ LỜI TRƯỚC CHƯA HỢP LỆ: {problem}. "
                    "Trả lại TOÀN BỘ JSON đúng schema, không kèm chữ nào khác.")
    raise GeminiError(
        f"AI trả dữ liệu chưa đúng định dạng sau {JSON_ATTEMPTS} lần thử ({problem}). "
        "Hãy bấm thử lại.", usage)


def prepare_image(raw: bytes) -> tuple[bytes, str]:
    """Thu nhỏ và chuẩn hóa ảnh trang sách thành JPEG trước khi gửi cho Gemini."""
    with Image.open(io.BytesIO(raw)) as img:
        img = img.convert("RGB")
        img.thumbnail((IMAGE_MAX_SIDE, IMAGE_MAX_SIDE))
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=85)
    return buf.getvalue(), "image/jpeg"


# ---------------------------------------------------------------- schema gửi Gemini
_S = {"type": "STRING"}
_SA = {"type": "ARRAY", "items": _S}

EXTRACTION_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "page_title": _S, "text": _S, "key_points": _SA, "picture_descriptions": _SA,
        "exercises": _SA, "questions_in_book": _SA, "hard_words": _SA, "needs_review": _SA,
        "confidence": {"type": "STRING", "enum": ["cao", "trung_binh", "thap"]},
    },
    "required": ["page_title", "text", "key_points", "picture_descriptions", "exercises",
                 "questions_in_book", "hard_words", "needs_review", "confidence"],
}

SLIDE_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "id": _S,
        "layout": {"type": "STRING", "enum": [l.value for l in Layout]},
        "title": _S, "minutes": {"type": "INTEGER"}, "purpose": _S,
        "slide_content": {
            "type": "OBJECT",
            "properties": {"headline": _S, "bullets": _SA, "question": _S, "options": _SA,
                           "correct_options": {"type": "ARRAY", "items": {"type": "INTEGER"}}},
            "required": ["headline", "bullets", "question", "options", "correct_options"],
        },
        "teacher_question": _S, "expected_answer": _S, "teacher_script": _S,
        "class_organization": _S, "support_weak": _S, "challenge_strong": _S,
        "source_refs": _SA,
    },
    "required": ["id", "layout", "title", "minutes", "purpose", "slide_content",
                 "teacher_question", "expected_answer", "teacher_script", "class_organization",
                 "support_weak", "challenge_strong", "source_refs"],
}

PLAN_SCHEMA = {
    "type": "OBJECT",
    "properties": {"review_notes": _SA, "slides": {"type": "ARRAY", "items": SLIDE_SCHEMA}},
    "required": ["review_notes", "slides"],
}


# ---------------------------------------------------------------- chặng A
def extract_pages(lesson: dict, page_files: list[tuple[bytes, str]],
                  usage: dict | None = None) -> tuple[Extraction, dict]:
    usage = usage if usage is not None else new_usage()
    if ai_mode() == "gemini":
        prompt = _prompt("01-extract.md", grade=lesson["grade"], subject=lesson["subject"],
                         title=lesson["title"], n_pages=len(page_files))

        def validate(payload: dict) -> Extraction:
            payload["is_demo"] = False
            payload["demo_note"] = ""
            return Extraction.model_validate(payload)

        images = [prepare_image(raw) for raw, _ in page_files]
        return _gemini_structured(prompt, images, EXTRACTION_SCHEMA, validate, usage, 16384,
                                  thinking="low"), usage
    # Demo xác định: không đọc ảnh, trả khung mẫu ghi rõ là demo.
    ext = Extraction(
        page_title=lesson["title"],
        text=(
            f"[DEMO] Hệ thống chưa có GEMINI_API_KEY nên chưa đọc được {len(page_files)} ảnh "
            f"trang sách. Giáo viên dán hoặc gõ nội dung chính của bài “{lesson['title']}” "
            f"({lesson['subject']} lớp {lesson['grade']}) vào ô này, sửa lại cho đúng sách, "
            "rồi bấm tạo dàn ý. Khi gắn khóa Gemini, bước này sẽ tự đọc chữ, tranh và bài tập."
        ),
        key_points=["[DEMO] Ý chính 1 — giáo viên sửa lại theo sách",
                    "[DEMO] Ý chính 2 — giáo viên sửa lại theo sách"],
        picture_descriptions=["[DEMO] Mô tả tranh sẽ hiện ở đây khi đọc bằng Gemini."],
        exercises=["[DEMO] Bài tập trong sách — giáo viên bổ sung."],
        questions_in_book=[],
        hard_words=[],
        needs_review=["Chế độ demo: nội dung chưa được AI đọc, giáo viên phải tự nhập và rà soát."],
        confidence="thap",
        is_demo=True,
        demo_note="Kết quả demo (chưa gắn GEMINI_API_KEY), không phải nội dung AI đọc từ ảnh.",
    )
    return ext, usage


# ---------------------------------------------------------------- chặng B + D
class PlanRejected(GeminiError):
    """Dàn ý AI vẫn chưa qua luật cứng sau các vòng sửa."""


def _bullet_rules() -> str:
    lines = []
    for layout in Layout:
        n, length = LAYOUT_BULLET_BUDGET.get(layout.value, DEFAULT_BULLET_BUDGET)
        lines.append(f"  - {layout.value} ({LAYOUT_LABELS_VI[layout]}): tối đa {n} ý, mỗi ý ≤ {length} ký tự")
    return "\n".join(lines)


def _bullets(items: list[str]) -> str:
    return "\n".join(f"- {x}" for x in items if x.strip()) or "(không có)"


def _normalize_ids(slides: list) -> None:
    ids = [s.get("id") for s in slides if isinstance(s, dict)]
    if len(set(ids)) != len(ids) or not all(ids):
        for i, s in enumerate(slides):
            if isinstance(s, dict):
                s["id"] = f"s{i + 1:02d}"


def check_plan(lesson: dict, payload: dict, from_ai: bool) -> tuple[LessonPlan | None, dict[str | None, list[str]]]:
    """Kiểm luật cứng. Trả (plan, {}) nếu đạt, hoặc (None, lỗi theo mã slide; None = lỗi cả bài)."""
    slides = payload.get("slides")
    if not isinstance(slides, list) or not slides:
        return None, {None: ["chưa có danh sách slide"]}
    _normalize_ids(slides)
    issues: dict[str | None, list[str]] = {}
    for s in slides:
        if not isinstance(s, dict):
            issues.setdefault(None, []).append("có slide không phải object JSON")
            continue
        sid = s["id"]
        try:
            spec = SlideSpec.model_validate(s)
        except ValidationError as e:
            issues.setdefault(sid, []).extend(vi_error(err) for err in e.errors())
            continue
        if from_ai:
            bad = [r for r in spec.source_refs
                   if not r.lower().startswith((SOURCE_BOOK_PREFIX.lower(), SOURCE_EXTRA_PREFIX.lower()))]
            if bad:
                issues.setdefault(sid, []).append(
                    f"nguồn ý phải bắt đầu bằng “{SOURCE_BOOK_PREFIX} N: …” (có trong sách) hoặc "
                    f"“{SOURCE_EXTRA_PREFIX}: …” (ví dụ/gợi ý ngoài sách); đang ghi: {bad[0][:60]}")
    if issues:
        return None, issues
    data = {
        "title": lesson["title"], "grade": lesson["grade"], "subject": lesson["subject"],
        "book_series": lesson.get("book_series", ""), "duration_min": lesson["duration_min"],
        "is_demo": False, "demo_note": "",
        "review_notes": [n for n in payload.get("review_notes") or [] if isinstance(n, str) and n.strip()],
        "slides": slides,
    }
    try:
        return LessonPlan.model_validate(data), {}
    except ValidationError as e:
        return None, {None: [vi_error(err) for err in e.errors()]}


def _issues_text(issues: dict[str | None, list[str]]) -> str:
    lines = [f"- Cả bài: {m}" for m in issues.get(None, [])]
    lines += [f"- Slide {sid}: {m}" for sid, msgs in issues.items() if sid for m in msgs]
    return "\n".join(lines)


def plan_lesson(lesson: dict, extraction: Extraction,
                usage: dict | None = None) -> tuple[LessonPlan, dict]:
    usage = usage if usage is not None else new_usage()
    if ai_mode() != "gemini":
        return compress_plan(_mock_plan(lesson, extraction)), usage
    lo, hi = expected_slide_range(lesson["duration_min"])
    common = dict(duration_min=lesson["duration_min"], slide_min=lo, slide_max=hi,
                  bullet_rules=_bullet_rules(), title_max=TITLE_MAX, headline_max=HEADLINE_MAX,
                  question_max=QUESTION_MAX, option_max=OPTION_MAX, options_max=OPTIONS_MAX)
    prompt = _prompt(
        "02-plan.md", grade=lesson["grade"], subject=lesson["subject"], title=lesson["title"],
        confidence=extraction.confidence, extraction_text=extraction.text[:15000],
        key_points=_bullets(extraction.key_points),
        pictures=_bullets(extraction.picture_descriptions),
        exercises=_bullets(extraction.exercises),
        questions_in_book=_bullets(extraction.questions_in_book),
        hard_words=_bullets(extraction.hard_words),
        needs_review=_bullets(extraction.needs_review), **common,
    )

    def as_payload(payload: dict) -> dict:
        if not isinstance(payload.get("slides"), list):
            raise ValueError("thiếu mảng slides")
        return payload

    payload = _gemini_structured(prompt, None, PLAN_SCHEMA, as_payload, usage)
    issues: dict[str | None, list[str]] = {}
    for _ in range(PLAN_REPAIR_ROUNDS + 1):
        plan, issues = check_plan(lesson, payload, from_ai=True)
        if plan is not None:
            # AI không nhắc gì mà bước đọc có chỗ chưa chắc: vẫn nhắc giáo viên rà lại.
            if not plan.review_notes:
                plan.review_notes = list(extraction.needs_review)
            return plan, usage
        if _ == PLAN_REPAIR_ROUNDS:
            break
        bad_ids = [sid for sid in issues if sid]
        if bad_ids and None not in issues:
            # Chỉ yêu cầu AI làm lại đúng các slide còn thiếu/sai, giữ nguyên phần đã đạt.
            current = [s for s in payload["slides"] if s.get("id") in bad_ids]
            fix = _gemini_structured(
                _prompt("05-repair.md", scope="CHỈ CÁC SLIDE BỊ LỖI dưới đây (giữ nguyên id, layout, minutes)",
                        issues=_issues_text(issues),
                        current_json=json.dumps({"slides": current}, ensure_ascii=False),
                        **common) + "\n\n" + prompt_context(prompt),
                None, PLAN_SCHEMA, as_payload, usage)
            fixed = {s.get("id"): s for s in fix["slides"] if isinstance(s, dict)}
            payload["slides"] = [fixed.get(s.get("id"), s) for s in payload["slides"]]
        else:
            payload = _gemini_structured(
                _prompt("05-repair.md", scope="TOÀN BỘ DÀN Ý (giữ nguyên những slide không bị nêu lỗi)",
                        issues=_issues_text(issues),
                        current_json=json.dumps(payload, ensure_ascii=False), **common)
                + "\n\n" + prompt_context(prompt),
                None, PLAN_SCHEMA, as_payload, usage)
    raise PlanRejected(
        "Dàn ý AI soạn vẫn chưa đạt luật cứng sau "
        f"{PLAN_REPAIR_ROUNDS} lần yêu cầu sửa: {_issues_text(issues)[:600]} Hãy bấm tạo lại.", usage)


def prompt_context(plan_prompt: str) -> str:
    """Phần nội dung trang sách của prompt soạn bài, gửi kèm khi yêu cầu sửa."""
    marker = "NỘI DUNG TRANG SÁCH ĐÃ DUYỆT"
    i = plan_prompt.find(marker)
    return plan_prompt[i:] if i >= 0 else ""


def _clip(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def _mock_plan(lesson: dict, extraction: Extraction) -> LessonPlan:
    """Dàn ý demo xác định theo khung 12 bố cục, bám tiêu đề/ý chính đã nhập."""
    title = lesson["title"]
    duration = lesson["duration_min"]
    keys = [k for k in extraction.key_points if k.strip()] or ["Ý chính của bài"]
    k1 = keys[0].replace("[DEMO] ", "")[:80]
    k2 = (keys[1] if len(keys) > 1 else keys[0]).replace("[DEMO] ", "")[:80]
    src = "Nội dung giáo viên nhập ở bước đọc trang (demo)"
    seq: list[tuple[Layout, str, str, list[str], str, str]] = [
        (Layout.cover, title, f"{lesson['subject']} lớp {lesson['grade']}",
         [title, f"Tiết học {duration} phút"],
         f"Em đoán bài “{title}” sẽ nói về điều gì?",
         "Học sinh dự đoán dựa trên tên bài."),
        (Layout.warmup, "Khởi động: Đoán nhanh", "Trò chơi mở đầu",
         ["Nhìn tranh hoặc nghe gợi ý", "Đoán trong 5 giây", "Giải thích lý do"],
         "Gợi ý này làm em nhớ tới điều gì?",
         "Học sinh nêu liên hệ ban đầu với bài học."),
        (Layout.objectives, "Hôm nay em sẽ học", "Ba điều em làm được",
         ["Hiểu ý chính của bài", "Làm được bài tập trong sách", "Vận dụng vào việc thật"],
         "Điều nào em thấy dễ nhất?",
         "Học sinh chọn một mục tiêu."),
        (Layout.observe, "Quan sát tranh", "Nhìn kỹ — nghĩ sâu",
         ["Ai hoặc vật gì trong tranh?", "Đang làm gì?", "Điều gì sắp xảy ra?"],
         "Chi tiết nào quan trọng nhất trong tranh?",
         "Học sinh chỉ ra chi tiết và giải thích."),
        (Layout.explore, "Khám phá ý chính 1", k1,
         [k1, "Ví dụ gần gũi quanh em", "Điều cần nhớ"],
         "Em hiểu ý này như thế nào? Cho một ví dụ.",
         "Học sinh diễn đạt lại ý chính bằng lời của mình kèm ví dụ."),
        (Layout.explore, "Khám phá ý chính 2", k2,
         [k2, "So sánh với ý trước", "Điều cần nhớ"],
         "Ý này khác ý trước ở điểm nào?",
         "Học sinh nêu điểm giống và khác."),
        (Layout.knowledge, "Điều cần nhớ", "Sơ đồ kiến thức",
         [k1, k2, "Vận dụng vào đời sống"],
         "Ba ý này liên quan với nhau thế nào?",
         "Học sinh nối các ý thành một câu hoàn chỉnh."),
        (Layout.practice, "Luyện tập", "Chọn đáp án đúng",
         ["Làm cá nhân, giơ thẻ đáp án"],
         "Đáp án nào đúng nhất? Vì sao?",
         "Đáp án A đúng theo ý chính của bài; các đáp án còn lại sai hoặc chưa đủ."),
        (Layout.discussion, "Thảo luận cặp", "Hai bạn cùng nghĩ",
         ["Mỗi bạn nói một ý", "Thống nhất một đáp án chung"],
         "Cặp em thống nhất điều gì?",
         "Mỗi cặp nêu một ý đã thống nhất kèm lý do."),
        (Layout.apply, "Vận dụng tình huống", "Áp dụng vào việc thật",
         ["Đọc tình huống", "Chọn cách xử lý", "Giải thích lý do"],
         "Em sẽ làm gì trong tình huống này?",
         "Học sinh đề xuất hành động phù hợp kiến thức bài học."),
        (Layout.quiz, "Kiểm tra nhanh", "Chọn đáp án đúng nhất",
         ["Giơ thẻ A, B hoặc C"],
         "Đáp án nào đúng nhất?",
         "Đáp án A đúng; giáo viên chữa nhanh các lựa chọn sai."),
        (Layout.summary, "Ba điều em nhớ", "Tổng kết tiết học",
         [k1, k2, "Một việc em sẽ làm"],
         "Điều nào em nhớ nhất?",
         "Học sinh nêu một điều nhớ nhất."),
        (Layout.homework, "Dặn dò", "Việc em làm ở nhà",
         ["Đọc lại bài trong sách", "Hoàn thành bài tập được giao", "Chuẩn bị bài sau"],
         "Em sẽ làm việc nào trước?",
         "Học sinh nêu thứ tự thực hiện."),
    ]
    weights = [1, 3, 2, 4, 4, 4, 3, 3, 3, 3, 2, 2, 1]
    minutes = distribute_minutes(duration, weights)
    slides: list[SlideSpec] = []
    for i, ((layout, s_title, headline, bullets, question, answer), mins) in enumerate(zip(seq, minutes), 1):
        budget = LAYOUT_BULLET_BUDGET.get(layout.value, DEFAULT_BULLET_BUDGET)
        options: list[str] = []
        correct: list[int] = []
        if layout in (Layout.practice, Layout.quiz):
            options = ["A. Đáp án đúng theo bài học", "B. Đáp án chưa đúng",
                       "C. Đáp án chưa đầy đủ"]
            if layout == Layout.practice:
                options.append("D. Đáp án sai")
            correct = [0]
        slides.append(SlideSpec(
            id=f"s{i:02d}", layout=layout, title=_clip(s_title, TITLE_MAX), minutes=mins,
            purpose=f"[DEMO] Hoạt động {s_title.lower()} trong tiết {duration} phút.",
            slide_content=SlideContent(headline=_clip(headline, HEADLINE_MAX),
                                       bullets=[_clip(b, budget[1]) for b in bullets[:budget[0]]],
                                       question=_clip(question, QUESTION_MAX), options=options,
                                       correct_options=correct),
            teacher_question=question,
            expected_answer=answer,
            teacher_script=f"[DEMO] Giáo viên dẫn vào hoạt động “{s_title}”, nêu yêu cầu ngắn gọn, "
                           "quan sát học sinh làm và chốt ý trước khi chuyển slide.",
            class_organization="Cả lớp nghe yêu cầu; cá nhân hoặc cặp đôi thực hiện tùy hoạt động.",
            support_weak="Gợi ý bằng câu hỏi nhỏ hơn hoặc cho chọn trong các lựa chọn sẵn.",
            challenge_strong="Yêu cầu giải thích lý do hoặc nêu thêm ví dụ khác.",
            source_refs=[src],
        ))
    return LessonPlan(
        title=title, grade=lesson["grade"], subject=lesson["subject"],
        book_series=lesson.get("book_series", ""), duration_min=duration,
        is_demo=True,
        demo_note="Dàn ý demo xác định (chưa gắn GEMINI_API_KEY). Gắn khóa Gemini để AI soạn "
                  "bám nội dung trang sách thật.",
        slides=slides,
    )


# ---------------------------------------------------------------- chặng C
def compress_plan(plan: LessonPlan) -> LessonPlan:
    """Chặng C cho dàn ý demo: luật xác định giữ mặt slide trong ngân sách ký tự.

    Dàn ý AI không đi qua hàm này: vượt ngân sách thì AI được yêu cầu tự rút gọn
    (vòng sửa ở plan_lesson) để không cắt mất ý.
    """
    for slide in plan.slides:
        c = slide.slide_content
        n, length = LAYOUT_BULLET_BUDGET.get(slide.layout.value, DEFAULT_BULLET_BUDGET)
        c.headline = c.headline[:HEADLINE_MAX]
        c.bullets = [b if len(b) <= length else b[:length - 1].rstrip() + "…" for b in c.bullets[:n]]
        c.question = c.question[:QUESTION_MAX]
    return plan
