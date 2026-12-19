# CSAI 203 - Online Quiz & Auto-Grading System (Team 05)
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    APP_CONFIG=production \
    DATABASE_URL=sqlite:////data/quiz_system.db

WORKDIR /app

COPY deployment/requirements.txt deployment/requirements.txt
RUN pip install --no-cache-dir -r deployment/requirements.txt

COPY src ./src
COPY deployment/entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh && mkdir -p /data

EXPOSE 5000
VOLUME ["/data"]
ENTRYPOINT ["/entrypoint.sh"]
