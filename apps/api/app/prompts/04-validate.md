# Chặng D — Kiểm định
Lớp 1 (luật cứng bằng mã, luôn chạy — services.check_plan + schemas.py): schema Pydantic,
số slide theo thời lượng, tổng phút khớp, trường bắt buộc, layout hợp lệ, đủ 12 bố cục khi
có từ 12 slide, ngân sách ký tự theo bố cục, đáp án nằm trong lựa chọn, nguồn ý ghi
"Trang N: …" hoặc "Mở rộng: …". Lỗi được gửi lại cho AI theo từng slide (05-repair.md).
Lớp 2 (AI rà soát, bật ở bản sản xuất): ý nào trong sách bị bỏ sót/bóp méo? Câu hỏi có hợp lứa
tuổi và đo đúng mục tiêu? Đáp án có sai/thiếu? Hoạt động có vừa thời lượng và khả thi?
Trả danh sách cảnh báo cho giáo viên, không tự ghi đè nội dung giáo viên đã sửa.
