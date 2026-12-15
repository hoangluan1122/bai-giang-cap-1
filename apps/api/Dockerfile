# Build từ gốc repo: docker build -f apps/api/Dockerfile .
FROM python:3.12-slim
WORKDIR /repo/apps/api
COPY apps/api/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY apps/api/app ./app
COPY packages /repo/packages
ENV DATA_DIR=/repo/data
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
