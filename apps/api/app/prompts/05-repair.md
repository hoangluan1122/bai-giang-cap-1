# Chặng D — Yêu cầu AI sửa đúng phần lỗi
Dàn ý bài giảng tiết {duration_min} phút bạn vừa soạn chưa qua kiểm định tự động.
Sửa {scope}. Chỉ sửa đúng các lỗi được nêu; bổ sung trường còn thiếu bằng nội dung thật
bám trang sách (không viết chung chung kiểu "giáo viên tự điền"); rút gọn chữ trên mặt slide
khi quá dài và chuyển phần chi tiết xuống teacher_script.

Lỗi cần sửa:
{issues}

Nhắc lại luật: {slide_min}–{slide_max} slide, tổng minutes đúng {duration_min};
title ≤ {title_max} ký tự, headline ≤ {headline_max}, question ≤ {question_max};
practice/quiz có 2–{options_max} lựa chọn ≤ {option_max} ký tự và correct_options hợp lệ;
số ý theo layout:
{bullet_rules}
source_refs mỗi mục bắt đầu bằng "Trang N: …" hoặc "Mở rộng: …".

JSON hiện tại:
{current_json}

Trả về object JSON {"review_notes": [...], "slides": [...]} chứa các slide đã sửa.
