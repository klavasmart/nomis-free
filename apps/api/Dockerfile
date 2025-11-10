FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

RUN apt-get update \ 
  && apt-get install -y --no-install-recommends curl \ 
  && rm -rf /var/lib/apt/lists/*

COPY apps/api/requirements.txt /app/requirements.txt
RUN pip install -U pip && pip install -r /app/requirements.txt

COPY apps/api/ /app/
COPY logging.ini /app/logging.ini

ENV API_HOST=0.0.0.0 \
    API_PORT=8081

EXPOSE 8081

HEALTHCHECK --interval=10s --timeout=2s --start-period=10s --retries=12 \
  CMD curl -fsS http://127.0.0.1:8081/api/health/ready || exit 1

CMD ["uvicorn","app.main:app","--host","0.0.0.0","--port","8081","--log-config","logging.ini"]
