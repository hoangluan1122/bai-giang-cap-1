# Bài giảng cấp 1 từ trang sách — MVP

[![CI](https://github.com/hoangluan1122/bai-giang-cap-1/actions/workflows/ci.yml/badge.svg)](https://github.com/hoangluan1122/bai-giang-cap-1/actions/workflows/ci.yml)

Hệ thống riêng giúp giáo viên tiểu học chụp/tải 2–6 trang sách, duyệt dàn ý tiết
35 phút (11–13 slide), trình chiếu slide đẹp và xuất PowerPoint sửa được kèm ghi
chú giáo viên + đáp án. Chỉ cấp 1 ở MVP; có slide + bài giảng + nhạc nền;
chưa làm cấp 2 và video.

Chuẩn nghiệm thu bê nguyên từ bản mẫu đã kiểm chứng: bài mẫu Đạo đức lớp 4
“Yêu lao động” 13 slide/35 phút, 12 bố cục theo hoạt động, mỗi slide đủ mục
đích, câu hỏi nguyên văn, đáp án, lời dẫn, tổ chức lớp, phân hóa học sinh
yếu/khá và nguồn ý từ trang sách.

## Chạy thử nhanh (người mới)

Cần cài sẵn: **Python 3.11+** và **Node.js 20+**. Mở 2 cửa sổ terminal ở thư mục gốc repo.

### Terminal 1 — Backend (FastAPI)

Windows (PowerShell):

```powershell
cd apps/api
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

macOS/Linux:

```bash
cd apps/api
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Kiểm tra: mở http://localhost:8000/health — thấy `"status":"ok"` là được, trường
`ai_mode` cho biết đang chạy `gemini` (AI thật) hay `demo`. Tài liệu API tự sinh
tại http://localhost:8000/docs.

### Terminal 2 — Frontend (Next.js)

```bash
cd apps/web
npm install
npm run dev
```

Mở http://localhost:3000, bấm **“Mở bài mẫu Yêu lao động”** để xem ngay
13 slide, đổi tông màu, bật nhạc nền, hiện đáp án và xuất PowerPoint. Muốn thử
luồng AI thật: chọn 2 ảnh mẫu trong `packages/shared/trang-mau/` (trang sách tự
vẽ để thử, trang 2 cố ý làm mờ một đoạn để xem AI có báo “cần rà lại” không).

## Gắn Gemini thật (GEMINI_API_KEY)

1. Tạo khóa tại Google AI Studio (tài khoản Google của bạn).
2. Chép `.env.example` thành `.env` **ở thư mục gốc repo** rồi điền:

```text
GEMINI_API_KEY=khóa-của-bạn
GEMINI_MODEL=gemini-3.5-flash
```

3. Khởi động lại backend. `/health` sẽ báo `"ai_mode":"gemini"`, đầu trang web
   hiện “AI Gemini thật (gemini-3.5-flash)”.

Quy tắc an toàn:

- Khóa chỉ được backend đọc từ biến môi trường `GEMINI_API_KEY` (file `.env`
  được nạp vào biến môi trường lúc khởi động; biến đặt sẵn trong hệ thống luôn
  được ưu tiên). Khóa không bao giờ gửi xuống trình duyệt, không ghi ra log,
  không nằm trong thông báo lỗi.
- `.env` đã có trong `.gitignore` — đừng commit file này.
- `gemini-2.5-flash` không còn mở cho tài khoản mới (Google trả 404), nên mặc
  định là `gemini-3.5-flash`. Đổi model chỉ cần sửa `GEMINI_MODEL`.
- Muốn sổ chi phí tính ra tiền: đặt thêm `GEMINI_PRICE_INPUT_PER_M` và
  `GEMINI_PRICE_OUTPUT_PER_M` (USD cho 1 triệu token, lấy từ bảng giá Google
  hiện hành). Không đặt thì chỉ ghi số token, cột chi phí để trống — hệ thống
  không tự đoán giá.

### Chế độ demo (chưa có khóa)

Không có `GEMINI_API_KEY` thì hệ thống chạy demo xác định: bước đọc trang trả
khung ghi rõ `[DEMO]` (độ chắc chắn “thấp”) để giáo viên tự nhập; dàn ý demo đủ
12 bố cục nhưng **không bám nội dung sách thật**. API trả `ai_mode: "demo"`,
`is_demo: true` kèm `demo_note`; giao diện gắn nhãn demo ở bước 2, 3, 4.

### AI làm gì và bị kiểm thế nào

- **Đọc trang (Gemini Vision):** trả JSON theo schema: chữ đọc được kèm mốc
  `[Trang N]`, ý chính, mô tả tranh, bài tập, câu hỏi in trong sách, từ khó, chỗ
  chưa chắc và mức chắc chắn (cao / trung bình / thấp). Chỗ mờ, bị che phải ghi
  vào “cần rà lại”, không được đoán. JSON sai hoặc thiếu trường → gửi lại lỗi cho
  AI, tối đa 3 lần; lỗi mạng/quá tải 429/5xx tự thử lại 3 lần.
- **Soạn dàn ý:** prompt chứa nội dung trang sách **đã được giáo viên duyệt**.
  Dàn ý phải qua luật cứng bằng mã: 11–13 slide cho tiết 35 phút, tổng phút đúng
  thời lượng, đủ 12 bố cục, đủ trường bắt buộc, giới hạn chữ theo bố cục, đáp án
  nằm trong lựa chọn, nguồn ý ghi `Trang N: …` (lấy từ sách) hoặc `Mở rộng: …`
  (ví dụ ngoài sách). Sai thì hệ thống chỉ ra lỗi từng slide và **yêu cầu AI sửa
  đúng phần thiếu** (tối đa 3 vòng) — không tự lấp bằng khung mẫu. Vẫn sai thì báo
  lỗi tiếng Việt, không lưu dàn ý.
- Mỗi lần gọi ghi vào bảng `usage_ledger` (số lần gọi, token vào/ra, chi phí nếu
  có giá) — kể cả lần thất bại.
- Thời gian thực đo (2 trang mẫu): đọc trang ~10–20 giây, soạn dàn ý 1–3 phút.

## Luồng sử dụng

1. **Tải trang sách:** nhập lớp/môn/tên bài/thời lượng, chọn 2–6 ảnh
   JPG/PNG/WebP (mỗi ảnh ≤ 10 MB). Máy chủ mở thử từng ảnh, file giả đuôi bị từ chối.
2. **Nội dung bài:** rà/sửa mọi mục AI đọc được; mức chắc chắn và danh sách
   “cần rà lại” hiện rõ (điểm duyệt 1).
3. **Dàn ý & kịch bản:** sửa mọi trường của từng slide, có bộ đếm ký tự, chọn
   đáp án đúng, xem “Giáo viên cần kiểm tra lại” (điểm duyệt 2). Tổng phút phải khớp tiết.
4. **Trình chiếu & xuất file:** đổi 3 tông màu, phím ← →, hiện đáp án ở slide
   luyện tập/kiểm tra, nhạc nền WebAudio bật/tắt, xuất `.pptx` 16:9 kèm ảnh
   trang sách và speaker notes đầy đủ kịch bản dạy. Trong PowerPoint, đáp án ở
   slide luyện tập/kiểm tra hiện ra khi bấm chuột.

Mọi bước có báo đang xử lý (đếm giây), lỗi tiếng Việt kèm nút **Thử lại**. Bài
đang làm tự lưu nháp trên trình duyệt; mở lại trang sẽ hỏi có tiếp tục không.

## Cấu trúc repo

```text
apps/web/          Next.js + React + TypeScript + Tailwind (giao diện, xem trước slide)
apps/api/          FastAPI + Pydantic + python-pptx (API, pipeline AI, xuất PPTX)
  app/prompts/     Prompt 4 chặng: trích xuất, soạn dàn ý, nén mặt slide, kiểm định
  tests/           Test vàng: bài mẫu, luật cứng, luồng demo, xuất PPTX
packages/shared/   Bài mẫu dùng chung + JSON Schema LessonPlan/SlideSpec
docs/              Kiến trúc, điểm nối sản xuất, lộ trình
docker-compose.yml Cấu hình sẵn PostgreSQL/Redis/API/Web cho giai đoạn sản xuất
```

## Kiểm chứng

```bash
cd apps/api && python -m pytest tests -q        # dùng python trong .venv
cd apps/web && npm run typecheck && npm run build
```

Kiểm thử backend luôn chạy ở chế độ demo/giả lập (không đọc `.env`, không tốn
lượt gọi Gemini). Gồm: bài mẫu vàng 13 slide/35 phút/12 bố cục, sai tổng phút,
thiếu trường bắt buộc, chữ quá dài, thiếu bố cục, ảnh giả đuôi, quá 6 trang,
không có khóa → demo, Gemini trả JSON hỏng rồi đúng, JSON hỏng mãi → lỗi 502
tiếng Việt có ghi sổ token, lỗi khóa 403 không lộ khóa, quá tải 503 tự thử lại,
dàn ý thiếu trường → chỉ yêu cầu AI sửa đúng slide đó, xuất PPTX mở lại được với
đủ speaker notes, không khung chữ nào tràn ở cả 3 tông màu.

Trên GitHub, mỗi lần đẩy lên `main` hoặc mở pull request, GitHub Actions tự chạy
cả hai lệnh trên (`.github/workflows/ci.yml`, không cần khóa Gemini).

**Soát bản PPTX bằng mắt** (tùy chọn, cần LibreOffice): chuyển file xuất ra PDF
để xem chữ tiếng Việt, tràn chữ, vị trí ảnh trang sách:

```bash
soffice --headless --convert-to pdf data/exports/<file>.pptx
```

## Phần còn là demo / chưa nối

- **Chưa có:** đăng nhập giáo viên, hạn mức lượt tạo, PostgreSQL/Redis/Celery
  (đã có khung trong `docker-compose.yml` nhưng mã chưa dùng), lưu trữ đám mây.
- **Job AI chạy đồng bộ:** trình duyệt chờ trong lúc soạn dàn ý (1–3 phút);
  đóng tab giữa chừng thì phải bấm lại.
- **Chi phí:** chỉ tính ra tiền khi đặt biến giá; mặc định chỉ có số token.
- **Hiệu ứng hiện đáp án** trong PPTX mới kiểm bằng cấu trúc file và LibreOffice,
  chưa thử trên Microsoft PowerPoint thật.
- Prompt `03-compress.md`, `04-validate.md` là tài liệu thiết kế; kiểm định
  thực tế do mã (`schemas.py`, `services.check_plan`) đảm nhận.

## Deploy lên máy chủ

Xem [HUONG-DAN-DEPLOY.md](HUONG-DAN-DEPLOY.md): Docker Compose (API + Web + Caddy HTTPS)
trên một máy Ubuntu, cài bằng `bash cai-dat-server.sh <tên-miền>`.

## Lưu trữ bản đầu và điểm nối sản xuất

MVP local dùng **SQLite + thư mục `data/`** (ảnh tải lên, file PPTX) để chạy
ngay không cần tài khoản dịch vụ ngoài. Job AI chạy đồng bộ (eager). Khi lên
sản xuất theo tài liệu kiến trúc:

- SQLite → **PostgreSQL/Supabase** (bảng users, lessons, lesson_pages,
  extractions, lesson_plans, slides, assets, exports, ai_jobs, usage_ledger),
  ảnh/PPTX → Supabase Storage hoặc S3/R2, đăng nhập giáo viên qua Supabase Auth.
- Job đồng bộ → **Redis + Celery** (worker AI, worker xuất PPTX), báo tiến
  trình bằng polling/SSE. `docker-compose.yml` đã để sẵn postgres/redis.
- Thêm hạn mức lượt tạo, sổ chi phí token (`usage_ledger` đã có khung),
  chính sách xóa ảnh trang sách và sao lưu.

Chi tiết: [docs/kien-truc.md](docs/kien-truc.md).

## Lưu ý bản quyền và riêng tư

Ảnh trang sách do giáo viên tải lên chỉ dùng để tạo bài giảng cho chính giáo
viên đó; hệ thống không dùng ảnh để huấn luyện mô hình. Khi gắn Gemini, ảnh
được gửi cho Google để đọc — giao diện đã thông báo rõ điều này.
