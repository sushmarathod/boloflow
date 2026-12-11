# Build from the repo root (the image needs data/seed):
#   docker build -f backend/Dockerfile -t boloflow-backend .
#   docker run -p 8080:8080 -e ADMIN_KEY=change-me boloflow-backend
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    STORE=memory

WORKDIR /app/backend
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/ /app/backend/
COPY data/seed/ /app/data/seed/

RUN useradd --create-home appuser
USER appuser

EXPOSE 8080
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8080"]
