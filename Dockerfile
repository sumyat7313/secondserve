FROM python:3.11-slim

WORKDIR /app

COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt

COPY backend backend
COPY data/sales.csv data/sales.csv
COPY scripts/docker-entrypoint.sh scripts/docker-entrypoint.sh
RUN chmod +x scripts/docker-entrypoint.sh

ENV APP_TIMEZONE=Asia/Singapore \
    DATA_FILE=/var/data/sales.csv \
    FRONTEND_ORIGIN_REGEX=https://.*\\.vercel\\.app

EXPOSE 8000

CMD ["scripts/docker-entrypoint.sh"]
