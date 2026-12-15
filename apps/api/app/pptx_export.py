"""Xuất PPTX 16:9 bằng python-pptx, giữ thiết kế ở mức khả thi.

Một SlideSpec → hai bộ dựng: frontend HTML/CSS và file PPTX ở đây dùng chung
tông màu (schemas.THEMES) và bố cục theo loại hoạt động. Speaker notes chứa
đầy đủ kịch bản dạy.
"""
from __future__ import annotations

import io
import re
from functools import lru_cache
from pathlib import Path

from lxml import etree
from PIL import Image, ImageFont
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.util import Inches, Pt

from .schemas import LAYOUT_LABELS_VI, THEMES, Layout, LessonPlan, SlideSpec

W, H = Inches(13.333), Inches(7.5)
FONT = "Calibri"  # font phổ biến, hỗ trợ dấu tiếng Việt; đổi tại đây nếu có font riêng


def _c(hex_color: str) -> RGBColor:
    return RGBColor.from_string(hex_color)


def _shape(slide, shape, x, y, w, h, fill: str, line: str | None = None):
    sp = slide.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    sp.fill.solid()
    sp.fill.fore_color.rgb = _c(fill)
    if line:
        sp.line.color.rgb = _c(line)
        sp.line.width = Pt(1.5)
    else:
        sp.line.fill.background()
    sp.shadow.inherit = False
    return sp


@lru_cache(maxsize=2)
def _measure_font(bold: bool):
    """Font đo bề ngang chữ: Calibri (Windows) hoặc Carlito (cùng số đo, có trên Linux)."""
    names = ("calibrib.ttf", "Carlito-Bold.ttf") if bold else ("calibri.ttf", "Carlito-Regular.ttf")
    dirs = (Path("C:/Windows/Fonts"), Path("/usr/share/fonts/truetype/crosextra"),
            Path("/usr/share/fonts/truetype/carlito"), Path("/Library/Fonts"))
    for d in dirs:
        for n in names:
            try:
                return ImageFont.truetype(str(d / n), 100)
            except OSError:
                continue
    return None


def _width_pt(text: str, size: float, bold: bool) -> float:
    font = _measure_font(bold)
    if font is None:  # shortcut: ước lượng 0.55 em/ký tự khi máy không có Calibri/Carlito
        return len(text) * size * 0.55
    return font.getlength(text) * size / 100


def _line_count(text: str, size: float, bold: bool, width_pt: float) -> int:
    lines = 0
    for para in text.split("\n"):
        line = ""
        lines += 1
        for word in para.split():
            trial = f"{line} {word}".strip()
            if line and _width_pt(trial, size, bold) > width_pt:
                lines += 1
                line = word
            else:
                line = trial
    return lines


def _fit_size(text: str, w: float, h: float, size: int, bold: bool) -> tuple[int, bool]:
    """Cỡ chữ lớn nhất (≤ size, ≥ 65% size) để chữ nằm gọn trong khung w×h inch."""
    inner_w, inner_h = (w - 0.2) * 72, (h - 0.1) * 72   # trừ lề mặc định của textbox
    paras = text.count("\n") + 1
    min_size = max(12, round(size * 0.65))
    for s_ in range(size, min_size - 1, -1):
        height = _line_count(text, s_, bold, inner_w) * s_ * 1.22 * 1.05 + (paras - 1) * 6
        if height <= inner_h:
            return s_, True
    return min_size, False


# Khung chữ không vừa kể cả khi đã thu nhỏ: export_pptx ghi lại để test bắt lỗi tràn.
_overflow: list[str] = []


def _text(slide, x, y, w, h, text: str, size: int, color: str,
          bold: bool = False, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP):
    size, fits = _fit_size(text, w, h, size, bold)
    if not fits:
        _overflow.append(text[:60])
    tx = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tx.text_frame
    tf.word_wrap = True
    tf.auto_size = MSO_AUTO_SIZE.NONE
    tf.vertical_anchor = anchor
    lines = text.split("\n")
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.text = line
        p.alignment = align
        p.font.size = Pt(size)
        p.font.bold = bold
        p.font.name = FONT
        p.font.color.rgb = _c(color)
        p.space_after = Pt(6)
        p.line_spacing = 1.05
    return tx


def _owl(slide, x: float, y: float, scale: float, theme: dict, pose: str) -> None:
    """Linh vật cú vẽ bằng hình khối; tư thế đổi theo loại slide."""
    s = scale
    # cánh (pose: wave giơ cao, think chạm mặt, cheer giơ hai bên, point chỉ bảng)
    wing_y = y + 0.55 * s
    if pose == "wave":
        _shape(slide, MSO_SHAPE.OVAL, x + 1.05 * s, y - 0.15 * s, 0.45 * s, 0.95 * s, theme["owl_wing"])
        _shape(slide, MSO_SHAPE.OVAL, x - 0.25 * s, wing_y, 0.45 * s, 0.95 * s, theme["owl_wing"])
    elif pose == "cheer":
        _shape(slide, MSO_SHAPE.OVAL, x + 1.1 * s, y - 0.1 * s, 0.45 * s, 0.95 * s, theme["owl_wing"])
        _shape(slide, MSO_SHAPE.OVAL, x - 0.3 * s, y - 0.1 * s, 0.45 * s, 0.95 * s, theme["owl_wing"])
    elif pose == "point":
        _shape(slide, MSO_SHAPE.OVAL, x + 1.05 * s, y + 0.35 * s, 0.85 * s, 0.4 * s, theme["owl_wing"])
        _shape(slide, MSO_SHAPE.OVAL, x - 0.25 * s, wing_y, 0.45 * s, 0.95 * s, theme["owl_wing"])
    else:  # think / mặc định
        _shape(slide, MSO_SHAPE.OVAL, x - 0.25 * s, wing_y, 0.45 * s, 0.95 * s, theme["owl_wing"])
        _shape(slide, MSO_SHAPE.OVAL, x + 1.0 * s, wing_y, 0.45 * s, 0.95 * s, theme["owl_wing"])
    # tai
    _shape(slide, MSO_SHAPE.ISOSCELES_TRIANGLE, x + 0.08 * s, y - 0.18 * s, 0.35 * s, 0.4 * s, theme["owl_body"])
    _shape(slide, MSO_SHAPE.ISOSCELES_TRIANGLE, x + 0.82 * s, y - 0.18 * s, 0.35 * s, 0.4 * s, theme["owl_body"])
    # thân + bụng
    _shape(slide, MSO_SHAPE.OVAL, x, y, 1.25 * s, 1.65 * s, theme["owl_body"])
    _shape(slide, MSO_SHAPE.OVAL, x + 0.28 * s, y + 0.78 * s, 0.7 * s, 0.72 * s, theme["owl_belly"])
    # mắt
    for ex in (x + 0.22 * s, x + 0.68 * s):
        _shape(slide, MSO_SHAPE.OVAL, ex, y + 0.32 * s, 0.36 * s, 0.36 * s, "FFFFFF")
        _shape(slide, MSO_SHAPE.OVAL, ex + 0.1 * s, y + 0.42 * s, 0.16 * s, 0.16 * s, "222222")
    # mỏ + chân
    beak = _shape(slide, MSO_SHAPE.ISOSCELES_TRIANGLE, x + 0.5 * s, y + 0.68 * s, 0.26 * s, 0.22 * s, theme["accent"])
    beak.rotation = 180
    _shape(slide, MSO_SHAPE.OVAL, x + 0.25 * s, y + 1.6 * s, 0.3 * s, 0.14 * s, theme["accent"])
    _shape(slide, MSO_SHAPE.OVAL, x + 0.7 * s, y + 1.6 * s, 0.3 * s, 0.14 * s, theme["accent"])


POSE_BY_LAYOUT = {
    Layout.cover: "wave", Layout.warmup: "cheer", Layout.objectives: "point",
    Layout.observe: "think", Layout.explore: "point", Layout.knowledge: "point",
    Layout.practice: "think", Layout.discussion: "wave", Layout.apply: "think",
    Layout.quiz: "cheer", Layout.summary: "cheer", Layout.homework: "wave",
}


def _background(slide, theme: dict) -> None:
    _shape(slide, MSO_SHAPE.RECTANGLE, 0, 0, 13.333, 7.5, theme["bg"])
    _shape(slide, MSO_SHAPE.OVAL, 11.3, -0.9, 2.6, 2.6, theme["sky"])       # mặt trời/mây
    _shape(slide, MSO_SHAPE.OVAL, -1.6, 5.9, 7.5, 2.6, theme["hill"])       # đồi trái
    _shape(slide, MSO_SHAPE.OVAL, 6.8, 6.25, 8.2, 2.4, theme["hill2"])      # đồi phải
    for cx, cy in ((1.2, 0.55), (4.6, 0.35), (8.4, 0.6)):                    # mây
        _shape(slide, MSO_SHAPE.OVAL, cx, cy, 1.5, 0.5, "FFFFFF")
        _shape(slide, MSO_SHAPE.OVAL, cx + 0.45, cy - 0.18, 0.8, 0.5, "FFFFFF")


def _progress(slide, idx: int, total: int, theme: dict) -> None:
    _shape(slide, MSO_SHAPE.ROUNDED_RECTANGLE, 0.55, 7.02, 9.6, 0.14, "FFFFFF")
    _shape(slide, MSO_SHAPE.ROUNDED_RECTANGLE, 0.55, 7.02, 9.6 * (idx + 1) / total, 0.14, theme["accent"])
    _text(slide, 10.35, 6.88, 2.4, 0.4, f"{idx + 1} / {total}", 13, theme["text"],
          bold=True, align=PP_ALIGN.RIGHT)


def _card(slide, x, y, w, h, theme: dict):
    return _shape(slide, MSO_SHAPE.ROUNDED_RECTANGLE, x, y, w, h, theme["card"], theme["sky"])


def _cropped_image(path: Path, target_ratio: float) -> io.BytesIO:
    """Cắt ảnh trang sách đúng tỉ lệ khung, tránh méo hình."""
    img = Image.open(path).convert("RGB")
    w, h = img.size
    ratio = w / h
    if ratio > target_ratio:
        new_w = int(h * target_ratio)
        left = (w - new_w) // 2
        img = img.crop((left, 0, left + new_w, h))
    else:
        new_h = int(w / target_ratio)
        top = (h - new_h) // 2
        img = img.crop((0, top, w, top + new_h))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=88)
    buf.seek(0)
    return buf


def page_index_for(spec: SlideSpec, n_pages: int, cursor: int) -> int | None:
    """Ảnh trang sách cho slide quan sát/khám phá: theo nguồn “Trang N”, nếu không có thì
    slide quan sát lấy lần lượt, slide khám phá không chèn ảnh (tránh ảnh lạc ý).
    Frontend dùng đúng luật này (SlidePreview.pageIndexFor)."""
    if n_pages == 0 or spec.layout not in (Layout.observe, Layout.explore):
        return None
    for ref in spec.source_refs:
        m = re.match(r"\s*Trang\s+(\d+)", ref, re.IGNORECASE)
        if m and 1 <= int(m.group(1)) <= n_pages:
            return int(m.group(1)) - 1
    return cursor % n_pages if spec.layout == Layout.observe else None


def _letters(spec: SlideSpec) -> str:
    opts = spec.slide_content.options
    return ", ".join(opts[i].split(".")[0].strip() if "." in opts[i][:3] else opts[i]
                     for i in spec.slide_content.correct_options)


def _click_to_show(slide, shapes) -> None:
    """Gắn hiệu ứng xuất hiện khi bấm chuột (một lần bấm hiện cả nhóm) — nút “hiện đáp án”."""
    if not shapes:
        return
    p = "http://schemas.openxmlformats.org/presentationml/2006/main"
    effects = []
    for k, sp in enumerate(shapes):
        node = "clickEffect" if k == 0 else "withEffect"
        effects.append(
            f'<p:par><p:cTn id="{5 + 2 * k}" presetID="10" presetClass="entr" presetSubtype="0" '
            f'fill="hold" nodeType="{node}"><p:stCondLst><p:cond delay="0"/></p:stCondLst><p:childTnLst>'
            f'<p:set><p:cBhvr><p:cTn id="{6 + 2 * k}" dur="1" fill="hold"><p:stCondLst>'
            f'<p:cond delay="0"/></p:stCondLst></p:cTn><p:tgtEl><p:spTgt spid="{sp.shape_id}"/>'
            f'</p:tgtEl><p:attrNameLst><p:attrName>style.visibility</p:attrName></p:attrNameLst>'
            f'</p:cBhvr><p:to><p:strVal val="visible"/></p:to></p:set></p:childTnLst></p:cTn></p:par>')
    xml = (
        f'<p:timing xmlns:p="{p}"><p:tnLst><p:par><p:cTn id="1" dur="indefinite" restart="never" '
        'nodeType="tmRoot"><p:childTnLst><p:seq concurrent="1" nextAc="seek"><p:cTn id="2" '
        'dur="indefinite" nodeType="mainSeq"><p:childTnLst><p:par><p:cTn id="3" fill="hold">'
        '<p:stCondLst><p:cond delay="indefinite"/></p:stCondLst><p:childTnLst><p:par>'
        '<p:cTn id="4" fill="hold"><p:stCondLst><p:cond delay="0"/></p:stCondLst><p:childTnLst>'
        + "".join(effects) +
        '</p:childTnLst></p:cTn></p:par></p:childTnLst></p:cTn></p:par></p:childTnLst></p:cTn>'
        '<p:prevCondLst><p:cond evt="onPrev" delay="0"><p:tgtEl><p:sldTgt/></p:tgtEl></p:cond>'
        '</p:prevCondLst><p:nextCondLst><p:cond evt="onNext" delay="0"><p:tgtEl><p:sldTgt/>'
        '</p:tgtEl></p:cond></p:nextCondLst></p:seq></p:childTnLst></p:cTn></p:par></p:tnLst></p:timing>')
    slide.element.append(etree.fromstring(xml))


def _notes(slide, spec: SlideSpec) -> None:
    answer = f"Lựa chọn đúng: {_letters(spec)}\n" if spec.slide_content.correct_options else ""
    text = (
        f"Mục đích: {spec.purpose}\n"
        f"Thời lượng: {spec.minutes} phút\n"
        f"Câu hỏi giáo viên hỏi: {spec.teacher_question}\n"
        f"{answer}"
        f"Đáp án dự kiến: {spec.expected_answer}\n"
        f"Lời dẫn/chuyển ý: {spec.teacher_script}\n"
        f"Tổ chức lớp: {spec.class_organization}\n"
        f"Hỗ trợ học sinh yếu: {spec.support_weak}\n"
        f"Thử thách học sinh khá: {spec.challenge_strong}\n"
        f"Nguồn ý từ trang sách: {'; '.join(spec.source_refs)}"
    )
    slide.notes_slide.notes_text_frame.text = text


def export_pptx(plan: LessonPlan, theme_id: str, page_images: list[Path],
                out_path: Path, overflow: list[str] | None = None) -> Path:
    """Dựng PPTX; overflow (nếu truyền) nhận các đoạn chữ không vừa khung dù đã thu nhỏ."""
    _overflow.clear()
    theme = THEMES.get(theme_id, THEMES["vuon-xanh"])
    prs = Presentation()
    prs.slide_width, prs.slide_height = W, H
    blank = prs.slide_layouts[6]
    total = len(plan.slides)
    image_cursor = 0

    for idx, spec in enumerate(plan.slides):
        slide = prs.slides.add_slide(blank)
        _background(slide, theme)
        c = spec.slide_content
        layout = spec.layout
        # nhãn hoạt động + thời lượng
        _shape(slide, MSO_SHAPE.ROUNDED_RECTANGLE, 0.55, 0.42, 3.4, 0.52, theme["primary"])
        _text(slide, 0.75, 0.5, 3.1, 0.4,
              f"{LAYOUT_LABELS_VI[layout]} · {spec.minutes} phút", 15, "FFFFFF", bold=True)

        if layout == Layout.cover:
            _text(slide, 0.7, 1.55, 8.6, 1.1, c.headline or f"{plan.subject} lớp {plan.grade}",
                  30, theme["primary"], bold=True)
            _text(slide, 0.7, 2.45, 8.8, 1.8, spec.title, 54, theme["text"], bold=True)
            _text(slide, 0.7, 4.35, 8.2, 1.2, "\n".join(c.bullets), 24, theme["muted"])
            if c.question:
                _card(slide, 0.7, 5.55, 8.2, 1.05, theme)
                _text(slide, 1.0, 5.72, 7.7, 0.8, c.question, 21, theme["text"], bold=True)
            _owl(slide, 10.15, 2.2, 1.9, theme, POSE_BY_LAYOUT[layout])
        elif layout in (Layout.objectives, Layout.summary):
            _text(slide, 0.7, 1.15, 11.9, 0.9, spec.title, 40, theme["text"], bold=True)
            items = (c.bullets + ["", "", ""])[:3]
            for i, item in enumerate(items):
                x = 0.7 + i * 4.05
                _card(slide, x, 2.25, 3.75, 2.75, theme)
                _shape(slide, MSO_SHAPE.OVAL, x + 0.3, 2.5, 0.72, 0.72, theme["accent"])
                _text(slide, x + 0.3, 2.61, 0.72, 0.5, str(i + 1), 24, "FFFFFF",
                      bold=True, align=PP_ALIGN.CENTER)
                _text(slide, x + 0.3, 3.4, 3.2, 1.5, item, 23, theme["text"], bold=True)
            if c.question:
                _text(slide, 0.7, 5.3, 10.2, 0.95, c.question, 22, theme["primary"], bold=True)
            _owl(slide, 11.65, 5.3, 0.8, theme, POSE_BY_LAYOUT[layout])
        elif layout == Layout.knowledge:
            _text(slide, 0.7, 1.15, 10.4, 0.9, spec.title, 40, theme["text"], bold=True)
            _shape(slide, MSO_SHAPE.OVAL, 5.15, 2.15, 3.05, 1.55, theme["primary"])
            _text(slide, 5.4, 2.35, 2.55, 1.15, c.headline or spec.title, 24, "FFFFFF",
                  bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
            items = (c.bullets + ["", "", ""])[:3]
            for i, item in enumerate(items):
                x = 0.7 + i * 4.05
                _card(slide, x, 4.25, 3.75, 1.95, theme)
                _text(slide, x + 0.3, 4.4, 3.2, 1.65, item, 22, theme["text"], bold=True,
                      anchor=MSO_ANCHOR.MIDDLE)
            _owl(slide, 11.35, 1.35, 0.95, theme, POSE_BY_LAYOUT[layout])
        elif layout in (Layout.practice, Layout.quiz):
            _text(slide, 0.7, 1.15, 10.4, 0.9, spec.title, 40, theme["text"], bold=True)
            _card(slide, 0.7, 2.05, 11.93, 1.15, theme)
            _text(slide, 1.0, 2.12, 11.3, 1.0, c.question or c.headline, 27,
                  theme["text"], bold=True, anchor=MSO_ANCHOR.MIDDLE)
            reveal = []
            for i, opt in enumerate(c.options[:4]):
                x = 0.7 + (i % 2) * 6.1
                y = 3.5 + (i // 2) * 1.35
                _card(slide, x, y, 5.83, 1.15, theme)
                _text(slide, x + 0.3, y + 0.1, 5.0, 0.95, opt, 22, theme["text"],
                      anchor=MSO_ANCHOR.MIDDLE)
                if i in c.correct_options:  # viền + dấu ✓ hiện khi giáo viên bấm chuột
                    ring = _shape(slide, MSO_SHAPE.ROUNDED_RECTANGLE, x, y, 5.83, 1.15,
                                  theme["card"], theme["primary"])
                    ring.fill.background()
                    ring.line.width = Pt(5)
                    tick = _shape(slide, MSO_SHAPE.OVAL, x + 5.2, y + 0.3, 0.55, 0.55, theme["primary"])
                    _set_label(tick, "✓", 20)
                    reveal += [ring, tick]
            if reveal:
                banner = _shape(slide, MSO_SHAPE.ROUNDED_RECTANGLE, 0.7, 6.25, 4.6, 0.6, theme["primary"])
                _set_label(banner, f"Đáp án: {_letters(spec)}", 18)
                reveal.append(banner)
                _click_to_show(slide, reveal)
            _owl(slide, 11.75, 0.62, 0.6, theme, POSE_BY_LAYOUT[layout])
        elif layout == Layout.homework:
            _text(slide, 0.7, 1.15, 11.9, 0.9, spec.title, 40, theme["text"], bold=True)
            _card(slide, 0.7, 2.2, 9.3, 3.9, theme)
            y = 2.55
            for item in c.bullets[:4]:
                _shape(slide, MSO_SHAPE.ROUNDED_RECTANGLE, 1.15, y + 0.05, 0.42, 0.42,
                       "FFFFFF", theme["primary"])
                _text(slide, 1.8, y - 0.08, 7.9, 0.8, item, 24, theme["text"],
                      anchor=MSO_ANCHOR.MIDDLE)
                y += 0.88
            _owl(slide, 10.6, 2.6, 1.35, theme, POSE_BY_LAYOUT[layout])
        else:  # warmup, observe, explore, discussion, apply
            _text(slide, 0.7, 1.15, 8.6, 0.9, spec.title, 38, theme["text"], bold=True)
            if c.headline:
                _text(slide, 0.7, 2.0, 8.4, 0.65, c.headline, 25, theme["primary"], bold=True)
            _card(slide, 0.7, 2.75, 7.9, 2.75, theme)
            _text(slide, 1.1, 3.0, 7.2, 2.3,
                  "\n".join(f"•  {b}" for b in c.bullets), 23, theme["text"])
            if c.question:
                _shape(slide, MSO_SHAPE.ROUNDED_RECTANGLE, 0.7, 5.75, 7.9, 0.95, theme["accent"])
                _text(slide, 0.95, 5.78, 7.45, 0.9, c.question, 20, "FFFFFF", bold=True,
                      anchor=MSO_ANCHOR.MIDDLE)
            # ảnh trang sách ở slide quan sát/khám phá: đúng trang mà slide lấy ý
            placed = False
            page = page_index_for(spec, len(page_images), image_cursor)
            if layout == Layout.observe:
                image_cursor += 1
            if page is not None:
                img_path = page_images[page]
                try:
                    _card(slide, 8.95, 1.35, 3.85, 4.55, theme)
                    slide.shapes.add_picture(_cropped_image(img_path, 3.55 / 4.25),
                                             Inches(9.1), Inches(1.5),
                                             Inches(3.55), Inches(4.25))
                    placed = True
                except Exception:
                    placed = False
            if not placed:
                _owl(slide, 10.15, 2.5, 1.55, theme, POSE_BY_LAYOUT[layout])

        _progress(slide, idx, total, theme)
        _notes(slide, spec)

    if overflow is not None:
        overflow.extend(_overflow)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(out_path))
    return out_path


def _set_label(shape, text: str, size: int) -> None:
    tf = shape.text_frame
    tf.text = text
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    p.font.size, p.font.bold, p.font.name = Pt(size), True, FONT
    p.font.color.rgb = _c("FFFFFF")
