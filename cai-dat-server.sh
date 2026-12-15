#!/usr/bin/env bash
set -euo pipefail
# Chạy trên máy EC2 Ubuntu, trong thư mục repo (sau git clone).
DOMAIN="${1:-}"
if [ -z "$DOMAIN" ]; then echo "Cách dùng: bash cai-dat-server.sh <ten-mien>  (vd 3-26-59-108.sslip.io)"; exit 1; fi
if ! command -v docker >/dev/null 2>&1; then
  sudo apt-get update -y
  sudo apt-get install -y ca-certificates curl unzip
  curl -fsSL https://get.docker.com | sudo sh
  sudo usermod -aG docker "$USER" || true
fi
if [ ! -f .env ]; then
  cp .env.prod.example .env
  sed -i "s|^DOMAIN=.*|DOMAIN=$DOMAIN|" .env
  echo "Đã tạo .env với DOMAIN=$DOMAIN. Điền GEMINI_API_KEY vào .env nếu muốn AI thật, rồi chạy lại script này."
fi
sudo docker compose --env-file .env -f docker-compose.prod.yml up -d --build
sudo docker compose --env-file .env -f docker-compose.prod.yml ps
echo "Xong. Mở https://$DOMAIN (chờ 1-2 phút cho chứng chỉ HTTPS)."
