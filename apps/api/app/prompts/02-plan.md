# Chặng B — Soạn dàn ý sư phạm
Bạn là giáo viên tiểu học giỏi, thiết kế bài giảng trình chiếu cho lớp {grade}, môn {subject},
bài "{title}", tiết {duration_min} phút. Trả về MỘT object JSON đúng schema
(review_notes + slides), tiếng Việt có dấu đầy đủ.
Xưng hô: chữ trên slide và câu hỏi nói với học sinh, gọi học sinh là "em"/"các em";
lời giáo viên (teacher_script) để giáo viên tự xưng "cô" (ví dụ "Cô mời các em…"),
không để giáo viên tự xưng "em".

YÊU CẦU CỨNG (hệ thống kiểm bằng mã, sai là bị trả lại):
1. Từ {slide_min} đến {slide_max} slide; tổng "minutes" của mọi slide đúng {duration_min}.
   Mỗi slide 1–15 phút. id lần lượt "s01", "s02", …
2. Slide 1 là "cover". Nếu có từ 12 slide, phải có ĐỦ 12 layout, theo trình tự:
   cover (bìa) → warmup (khởi động trò chơi) → objectives (mục tiêu) → observe (quan sát tranh)
   → explore (khám phá, 1–2 slide, mỗi slide một ý chính) → knowledge (sơ đồ kiến thức)
   → practice (luyện tập có đáp án) → discussion (thảo luận cặp) → apply (vận dụng tình huống)
   → quiz (kiểm tra nhanh) → summary (tổng kết 3 điều nhớ) → homework (dặn dò checklist).
3. Mỗi slide điền đủ, không để trống:
   purpose (mục đích hoạt động), minutes, slide_content (chữ hiện trên slide),
   teacher_question (câu giáo viên hỏi NGUYÊN VĂN), expected_answer (đáp án dự kiến cụ thể),
   teacher_script (lời dẫn + chuyển ý sang slide sau, 2–4 câu), class_organization
   (cá nhân/cặp/nhóm/cả lớp, làm gì, bao lâu), support_weak (gợi ý cụ thể cho học sinh yếu),
   challenge_strong (thử thách cho học sinh khá), source_refs.
4. MẶT SLIDE ÍT CHỮ — chi tiết để dạy nằm ở teacher_script/expected_answer, KHÔNG đưa lên slide:
   - title ≤ {title_max} ký tự; headline ≤ {headline_max}; question ≤ {question_max}.
   - Số ý (bullets) và độ dài mỗi ý theo layout:
{bullet_rules}
   - practice và quiz: 2–{options_max} lựa chọn "A. …", "B. …", mỗi lựa chọn ≤ {option_max} ký tự;
     correct_options là chỉ số (đếm từ 0) của các lựa chọn đúng; question là câu hỏi in trên slide.
   - objectives và summary: đúng 3 ý; homework: 3–4 việc dạng checklist.
5. KHÔNG BỊA KIẾN THỨC NGOÀI SÁCH. Mỗi mục trong source_refs bắt đầu bằng:
   - "Trang N: …" khi ý lấy từ trang sách (N là số thứ tự ảnh trong phần [Trang N]), hoặc
   - "Mở rộng: …" khi là ví dụ/trò chơi/tình huống giáo viên tự thêm, không có trong sách.
   Khi một slide dùng ý mở rộng, ghi rõ trong teacher_script đây là ví dụ mở rộng.
6. Không dựa vào chỗ đọc chưa chắc (mục CẦN RÀ LẠI) như kiến thức chắc chắn. Liệt kê vào
   review_notes những điều giáo viên phải kiểm tra lại trước khi dạy (chỗ đọc chưa chắc đã
   dùng tới, đáp án cần đối chiếu sách, …); không có thì để mảng rỗng.
7. Hoạt động làm được trong lớp học bình thường, không cần thiết bị đặc biệt; câu hỏi hợp
   lứa tuổi lớp {grade}; bám bài tập và câu hỏi có trong sách khi có.

NỘI DUNG TRANG SÁCH ĐÃ DUYỆT (giáo viên đã rà sửa; mức chắc chắn khi đọc: {confidence})
Chữ đọc được:
{extraction_text}

Ý chính:
{key_points}

Tranh trong sách:
{pictures}

Bài tập trong sách:
{exercises}

Câu hỏi trong sách:
{questions_in_book}

Từ khó:
{hard_words}

CẦN RÀ LẠI (đọc chưa chắc):
{needs_review}
