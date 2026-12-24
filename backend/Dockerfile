FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app

WORKDIR /app

RUN groupadd -r appuser && useradd -r -g appuser -d /app -s /sbin/nologin appuser

COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --no-cache-dir -r /app/backend/requirements.txt

COPY --chown=appuser:appuser backend /app/backend
RUN mkdir -p /app/data/reports && chown -R appuser:appuser /app/data

USER appuser

CMD ["uvicorn", "backend.app.main_api:app", "--host", "0.0.0.0", "--port", "8000"]
