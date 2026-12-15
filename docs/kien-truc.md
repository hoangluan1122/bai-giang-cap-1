# Kiến trúc MVP và điểm nối sản xuất

Tài liệu kiến trúc đầy đủ (19 trang) là bản PDF đi kèm dự án. File này tóm tắt
phần đã dựng trong repo và chỗ nối khi mở rộng.

## Đã dựng trong MVP local

| Thành phần | Hiện trạng |
|---|---|
| Frontend Next.js | Luồng 4 bước, xem trước slide 16:9 đủ 12 bố cục, 3 tông màu, linh vật cú SVG đổi tư thế, nhạc WebAudio, phím mũi tên, hiện đáp án |
| Backend FastAPI | Tạo bài, tải 2–6 ảnh (kiểm tra định dạng/dung lượng, tên file an toàn), trích xuất, sửa nội dung, tạo/sửa dàn ý, xuất PPTX |
| Pipeline AI | A trích xuất (Gemini Vision, JSON theo schema, thử lại có giới hạn; hoặc demo), B soạn dàn ý (Gemini JSON theo schema), D kiểm định luật cứng bằng mã + vòng sửa: lỗi từng slide được gửi lại AI để sửa đúng phần thiếu (05-repair.md). C nén chữ: giới hạn ký tự theo bố cục nằm trong luật cứng; bộ xuất PPTX tự thu nhỏ chữ cho vừa khung |
| SlideSpec | Nguồn sự thật duy nhất; web và PPTX dựng từ cùng dữ liệu + cùng tông màu |
| Xuất PPTX | python-pptx 16:9, hình khối/nền nhiều lớp, linh vật, ảnh trang sách cắt đúng tỉ lệ ở slide quan sát/khám phá, speaker notes đầy đủ |
| Lưu trữ | SQLite + `data/uploads`, `data/exports`; bảng ai_jobs/usage_ledger/exports đã có khung |
| Bài mẫu vàng | `packages/shared/sample-lesson.json` — 13 slide/35 phút, dùng cho demo và test |

## Máy trạng thái bài giảng

`created → uploaded → extracted → planned → exported`, lỗi AI ghi vào
`ai_jobs` với thông báo tiếng Việt; sửa dàn ý sau khi xuất đưa bài về
`planned`. Hai điểm duyệt của giáo viên: sau trích xuất và sau dàn ý.

## Điểm nối sản xuất (chưa nối trong MVP)

1. **Supabase/PostgreSQL:** thay `apps/api/app/db.py` bằng SQLAlchemy/asyncpg
   theo 10 bảng trong tài liệu kiến trúc; thêm `owner_id`, Row Level Security,
   Supabase Auth cho giáo viên, Storage cho ảnh/PPTX với URL ký có hạn.
2. **Redis + Celery:** chuyển `extract_pages`, `plan_lesson`, `export_pptx`
   thành task nền; API tạo job và trả `job_id`, frontend poll/SSE tiến trình.
   `docker-compose.yml` đã có sẵn postgres/redis và build context gốc repo.
3. **Chi phí/hạn mức:** `usage_ledger` đã ghi model + token mỗi lần gọi;
   thêm quota theo gói và khóa chống chạy trùng theo `lesson_id + stage + hash`.
4. **Chất lượng:** bộ bài mẫu vàng 20–30 bài nhiều môn/lớp, thang chấm bám
   sách/đủ ý dạy/đúng phút/không tràn chữ; render PPTX bằng LibreOffice để
   kiểm tra hình ảnh trước phát hành.
5. **OCR dự phòng:** chỉ thêm VietOCR/PaddleOCR/Tesseract `vie` khi cần chạy
   ngoại tuyến hoặc giảm chi phí trang chữ thuần; Vision vẫn là đường chính
   vì hiểu tranh, bảng và bài tập.

## Quyết định còn mở

Môn/bộ sách ưu tiên, linh vật chính thức, nhạc/giọng đọc (Vbee), thời hạn
lưu/xóa ảnh trang sách (đề xuất 30 ngày), mô hình thu phí.
