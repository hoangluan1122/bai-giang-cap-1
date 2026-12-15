# Deploy lên máy EC2 (AWS Sydney)

Máy chủ: bai-giang-cap-1, IP 3.26.59.108, tên miền tạm 3-26-59-108.sslip.io

## Lần đầu
```bash
git clone <link-repo> bai-giang-cap-1
cd bai-giang-cap-1
bash cai-dat-server.sh 3-26-59-108.sslip.io
```
Script tự cài Docker, tạo file .env, dựng frontend + backend + Caddy HTTPS.
Xong mở https://3-26-59-108.sslip.io

## Bật AI thật
Điền GEMINI_API_KEY vào file .env trên máy chủ (không commit .env lên GitHub),
rồi chạy lại: bash cai-dat-server.sh 3-26-59-108.sslip.io

## Cập nhật bản mới
```bash
cd bai-giang-cap-1
git pull
bash cai-dat-server.sh 3-26-59-108.sslip.io
```

## Kiểm tra / xem log
```bash
sudo docker compose --env-file .env -f docker-compose.prod.yml ps
sudo docker compose --env-file .env -f docker-compose.prod.yml logs -f --tail=100
```

## Lưu ý trước khi bật AI thật
- Bản này **chưa có đăng nhập**: ai có đường link cũng dùng được, và mỗi lượt
  đọc trang/soạn dàn ý tính vào hạn mức GEMINI_API_KEY của bạn. Chỉ gửi link cho
  người trong team; nên đặt giới hạn chi tiêu/quota cho khóa trên Google Cloud.
- Soạn dàn ý mất 1–3 phút, trình duyệt giữ kết nối chờ trong lúc đó — đừng đóng tab.
- Dữ liệu (ảnh trang sách, file PPTX, SQLite) nằm trong volume Docker `api-data`,
  không mất khi cập nhật bản mới; `docker compose down -v` sẽ xóa luôn dữ liệu.
