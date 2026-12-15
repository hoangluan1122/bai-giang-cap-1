"""Schema Pydantic + luật cứng cho bài giảng cấp 1.

SlideSpec là nguồn sự thật duy nhất: frontend xem trước và PPTX đều dựng
từ cùng cấu trúc này (theo tài liệu kiến trúc).
"""
from __future__ import annotations

import math
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator


class Layout(str, Enum):
    cover = "cover"            # bìa
    warmup = "warmup"          # khởi động trò chơi
    objectives = "objectives"  # mục tiêu
    observe = "observe"        # quan sát tranh
    explore = "explore"        # khám phá
    knowledge = "knowledge"    # sơ đồ kiến thức
    practice = "practice"      # luyện tập (hiện đáp án)
    discussion = "discussion"  # thảo luận cặp
    apply = "apply"            # vận dụng tình huống
    quiz = "quiz"              # kiểm tra nhanh
    summary = "summary"        # tổng kết 3 điều nhớ
    homework = "homework"      # dặn dò checklist


LAYOUT_LABELS_VI = {
    Layout.cover: "Bìa",
    Layout.warmup: "Khởi động",
    Layout.objectives: "Mục tiêu",
    Layout.observe: "Quan sát tranh",
    Layout.explore: "Khám phá",
    Layout.knowledge: "Kiến thức cần nhớ",
    Layout.practice: "Luyện tập",
    Layout.discussion: "Thảo luận cặp",
    Layout.apply: "Vận dụng",
    Layout.quiz: "Kiểm tra nhanh",
    Layout.summary: "Tổng kết",
    Layout.homework: "Dặn dò",
}

# Ngân sách ký tự mặt slide: chống tràn chữ từ khâu dữ liệu. Con số đo theo khung
# chữ ở pptx_export (cỡ chữ gốc, chữ tiếng Việt có dấu); bộ xuất vẫn thu nhỏ chữ
# dần nếu sát giới hạn, nên đây là trần cứng, không phải cỡ đẹp nhất.
TITLE_MAX = 50
HEADLINE_MAX = 60
BULLET_MAX = 60
BULLETS_MAX = 4
QUESTION_MAX = 100
OPTION_MAX = 60
OPTIONS_MAX = 4

# (số ý tối đa, ký tự tối đa mỗi ý) theo bố cục; khớp số khung vẽ ở web và PPTX.
LAYOUT_BULLET_BUDGET: dict[str, tuple[int, int]] = {
    "cover": (2, 40), "objectives": (3, 60), "summary": (3, 60), "knowledge": (3, 55),
    "practice": (1, 60), "quiz": (1, 60), "homework": (4, 60),
}
DEFAULT_BULLET_BUDGET = (4, 60)  # warmup, observe, explore, discussion, apply

# Tên trường tiếng Việt cho thông báo lỗi (giáo viên và prompt sửa lỗi của AI đều đọc).
FIELD_VI = {
    "id": "mã slide", "layout": "bố cục", "title": "tiêu đề", "minutes": "thời lượng",
    "purpose": "mục đích hoạt động", "slide_content": "nội dung mặt slide",
    "teacher_question": "câu hỏi giáo viên hỏi", "expected_answer": "đáp án dự kiến",
    "teacher_script": "lời dẫn/chuyển ý", "class_organization": "cách tổ chức lớp",
    "support_weak": "gợi ý cho học sinh yếu", "challenge_strong": "thử thách cho học sinh khá",
    "source_refs": "nguồn ý từ trang sách", "headline": "dòng nhấn", "bullets": "ý trên mặt slide",
    "question": "câu hỏi trên mặt slide", "options": "các lựa chọn",
    "correct_options": "đáp án đúng", "slides": "danh sách slide",
}


def vi_error(err: dict) -> str:
    """Đổi một lỗi Pydantic thành câu tiếng Việt dễ hiểu."""
    loc = [p for p in err.get("loc", ()) if isinstance(p, str) and p != "body"]
    field = FIELD_VI.get(loc[-1], loc[-1]) if loc else ""
    t, ctx = err.get("type", ""), err.get("ctx") or {}
    if t == "missing":
        return f"thiếu {field}"
    if t == "string_too_short":
        return f"{field} đang để trống"
    if t == "string_too_long":
        return f"{field} dài quá (tối đa {ctx.get('max_length')} ký tự)"
    if t == "too_short":
        return f"{field} cần ít nhất {ctx.get('min_length')} mục"
    if t == "too_long":
        return f"{field} có quá nhiều mục (tối đa {ctx.get('max_length')})"
    if t in ("greater_than_equal", "less_than_equal"):
        return f"{field} phải trong khoảng cho phép (nhận {err.get('input')!r})"
    if t == "enum":
        return f"{field} không hợp lệ (nhận {err.get('input')!r})"
    if t in ("int_parsing", "int_type", "string_type", "list_type", "model_type"):
        return f"{field} sai kiểu dữ liệu"
    msg = str(err.get("msg", "")).removeprefix("Value error, ")
    return f"{field}: {msg}" if field and t != "value_error" else msg


class SlideContent(BaseModel):
    headline: str = Field(default="", max_length=HEADLINE_MAX)
    bullets: list[str] = Field(default_factory=list, max_length=BULLETS_MAX)
    question: str = Field(default="", max_length=QUESTION_MAX)
    options: list[str] = Field(default_factory=list, max_length=OPTIONS_MAX)
    correct_options: list[int] = Field(default_factory=list)

    @field_validator("bullets")
    @classmethod
    def _bullets_len(cls, v: list[str]) -> list[str]:
        for b in v:
            if len(b) > BULLET_MAX:
                raise ValueError(f"Ý trên mặt slide quá dài ({len(b)} ký tự, tối đa {BULLET_MAX}): {b[:40]}…")
        return v

    @field_validator("options")
    @classmethod
    def _options_len(cls, v: list[str]) -> list[str]:
        for o in v:
            if len(o) > OPTION_MAX:
                raise ValueError(f"Lựa chọn quá dài ({len(o)} ký tự, tối đa {OPTION_MAX}): {o[:40]}…")
        return v

    @model_validator(mode="after")
    def _correct_in_range(self) -> "SlideContent":
        for i in self.correct_options:
            if i < 0 or i >= len(self.options):
                raise ValueError("Chỉ số đáp án đúng nằm ngoài danh sách lựa chọn.")
        return self


class SlideSpec(BaseModel):
    id: str = Field(min_length=1, max_length=40)
    layout: Layout
    title: str = Field(min_length=1, max_length=TITLE_MAX)
    minutes: int = Field(ge=1, le=15)
    purpose: str = Field(min_length=3)
    slide_content: SlideContent = Field(default_factory=SlideContent)
    teacher_question: str = Field(min_length=3)
    expected_answer: str = Field(min_length=3)
    teacher_script: str = Field(min_length=3)
    class_organization: str = Field(min_length=3)
    support_weak: str = Field(min_length=3)
    challenge_strong: str = Field(min_length=3)
    source_refs: list[str] = Field(min_length=1)

    @field_validator("source_refs")
    @classmethod
    def _refs_not_blank(cls, v: list[str]) -> list[str]:
        v = [r.strip() for r in v if r.strip()]
        if not v:
            raise ValueError("cần ghi nguồn ý từ trang sách (hoặc ghi rõ là ví dụ/gợi ý mở rộng)")
        return v

    @model_validator(mode="after")
    def _fit_layout(self) -> "SlideSpec":
        max_n, max_len = LAYOUT_BULLET_BUDGET.get(self.layout.value, DEFAULT_BULLET_BUDGET)
        bullets = self.slide_content.bullets
        if len(bullets) > max_n:
            raise ValueError(f"bố cục {LAYOUT_LABELS_VI[self.layout]} chỉ chứa tối đa {max_n} ý "
                             f"trên mặt slide (đang có {len(bullets)}) — chuyển phần thừa xuống lời dẫn")
        for b in bullets:
            if len(b) > max_len:
                raise ValueError(f"ý “{b[:30]}…” dài {len(b)} ký tự, bố cục "
                                 f"{LAYOUT_LABELS_VI[self.layout]} cho tối đa {max_len} ký tự")
        return self


# Nguồn ý hợp lệ cho bài do AI soạn: bám trang sách hoặc tự nhận là mở rộng.
SOURCE_BOOK_PREFIX = "Trang"
SOURCE_EXTRA_PREFIX = "Mở rộng"

class LessonPlan(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    grade: int = Field(ge=1, le=5)
    subject: str = Field(min_length=1, max_length=80)
    book_series: str = Field(default="", max_length=120)
    duration_min: int = Field(ge=15, le=60)
    is_demo: bool = False
    demo_note: str = ""
    review_notes: list[str] = Field(default_factory=list)  # chỗ giáo viên cần rà lại
    slides: list[SlideSpec] = Field(min_length=5)

    @model_validator(mode="after")
    def _hard_rules(self) -> "LessonPlan":
        errors = validate_plan_rules(self)
        if errors:
            raise ValueError(" ".join(errors))
        return self


CORE_LAYOUTS = {Layout.cover, Layout.objectives, Layout.explore, Layout.practice,
                Layout.quiz, Layout.summary, Layout.homework}


def expected_slide_range(duration_min: int) -> tuple[int, int]:
    """Tiết 35 phút → 11–13 slide; thời lượng khác tỉ lệ theo."""
    center = round(duration_min / 35 * 12)
    center = max(7, min(16, center))
    return center - 1, center + 1


def validate_plan_rules(plan: LessonPlan) -> list[str]:
    errors: list[str] = []
    lo, hi = expected_slide_range(plan.duration_min)
    n = len(plan.slides)
    if not (lo <= n <= hi):
        errors.append(
            f"Tiết {plan.duration_min} phút cần {lo}–{hi} slide, hiện có {n} slide."
        )
    total = sum(s.minutes for s in plan.slides)
    if total != plan.duration_min:
        errors.append(
            f"Tổng thời lượng các slide là {total} phút, phải đúng {plan.duration_min} phút."
        )
    ids = [s.id for s in plan.slides]
    if len(set(ids)) != len(ids):
        errors.append("Có slide trùng mã id.")
    if plan.slides and plan.slides[0].layout != Layout.cover:
        errors.append("Slide đầu tiên phải là bìa (layout=cover).")
    present = {s.layout for s in plan.slides}
    # Đủ 12 bố cục khi tiết có từ 12 slide; tiết ngắn hơn vẫn phải có khung cốt lõi.
    required = set(Layout) if n >= len(Layout) else CORE_LAYOUTS
    missing = [LAYOUT_LABELS_VI[l] for l in Layout if l in required and l not in present]
    if missing:
        errors.append(f"Thiếu bố cục: {', '.join(missing)}.")
    for s in plan.slides:
        if s.layout in (Layout.practice, Layout.quiz):
            if len(s.slide_content.options) < 2:
                errors.append(f"Slide “{s.title}” cần ít nhất 2 lựa chọn.")
            if not s.slide_content.correct_options:
                errors.append(f"Slide “{s.title}” chưa khai đáp án đúng.")
    return errors


class LessonCreate(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    grade: int = Field(ge=1, le=5)
    subject: str = Field(min_length=1, max_length=80)
    book_series: str = Field(default="", max_length=120)
    duration_min: int = Field(default=35, ge=15, le=60)


class Extraction(BaseModel):
    """Kết quả đọc trang sách (chặng A)."""

    page_title: str = ""
    text: str = ""
    key_points: list[str] = Field(default_factory=list)
    picture_descriptions: list[str] = Field(default_factory=list)
    exercises: list[str] = Field(default_factory=list)
    questions_in_book: list[str] = Field(default_factory=list)
    hard_words: list[str] = Field(default_factory=list)
    needs_review: list[str] = Field(default_factory=list)
    # Mức chắc chắn tổng thể khi đọc ảnh; "thap" khi ảnh mờ/thiếu trang.
    confidence: Literal["cao", "trung_binh", "thap"] = "trung_binh"
    is_demo: bool = False
    demo_note: str = ""

    @model_validator(mode="after")
    def _low_confidence_needs_reason(self) -> "Extraction":
        if self.confidence == "thap" and not self.needs_review:
            raise ValueError("mức chắc chắn thấp thì phải ghi rõ chỗ chưa chắc vào needs_review")
        return self


class ExtractionUpdate(BaseModel):
    """Giáo viên sửa nội dung đọc được; trường bỏ trống (None) thì giữ nguyên."""

    text: str = Field(default="", max_length=20000)
    key_points: list[str] | None = None
    picture_descriptions: list[str] | None = None
    exercises: list[str] | None = None
    questions_in_book: list[str] | None = None
    hard_words: list[str] | None = None
    needs_review: list[str] | None = None


class PlanUpdate(BaseModel):
    slides: list[SlideSpec]
    theme: str = Field(default="vuon-xanh", max_length=40)


class ExportRequest(BaseModel):
    theme: str = Field(default="vuon-xanh", max_length=40)


THEMES: dict[str, dict[str, Any]] = {
    "vuon-xanh": {
        "label": "Vườn xanh",
        "bg": "EAF7E3", "sky": "BDE8C3", "hill": "7BC47F", "hill2": "4E9B57",
        "primary": "1E7A46", "accent": "F2A93B", "card": "FFFFFF",
        "text": "173D28", "muted": "4A6B57", "owl_body": "8A5A33",
        "owl_belly": "F5E0C0", "owl_wing": "6E4423",
    },
    "bien-troi": {
        "label": "Biển trời",
        "bg": "E3F2FD", "sky": "A9D6F5", "hill": "6FB7E8", "hill2": "3E8CC7",
        "primary": "1565A6", "accent": "FF8A5B", "card": "FFFFFF",
        "text": "123A57", "muted": "47657C", "owl_body": "5B7C99",
        "owl_belly": "EAF3FA", "owl_wing": "41617E",
    },
    "nang-am": {
        "label": "Nắng ấm",
        "bg": "FFF4DE", "sky": "FFE0A8", "hill": "F5C26B", "hill2": "E89B3C",
        "primary": "B45F06", "accent": "D94F30", "card": "FFFFFF",
        "text": "4A2E12", "muted": "7A5B38", "owl_body": "9C6B30",
        "owl_belly": "FFF0D6", "owl_wing": "7A4F1D",
    },
}


def distribute_minutes(total: int, weights: list[float]) -> list[int]:
    """Chia tổng phút thành số nguyên theo trọng số, cộng đúng tổng."""
    raw = [total * w / sum(weights) for w in weights]
    mins = [max(1, math.floor(r)) for r in raw]
    while sum(mins) > total:
        i = max(range(len(mins)), key=lambda k: mins[k])
        if mins[i] <= 1:
            break
        mins[i] -= 1
    order = sorted(range(len(raw)), key=lambda k: raw[k] - math.floor(raw[k]), reverse=True)
    i = 0
    while sum(mins) < total:
        mins[order[i % len(order)]] += 1
        i += 1
    return mins
