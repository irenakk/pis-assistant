# Образ серверной части: API-сервер и обработчик индексации (различаются командой запуска)
FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY alembic.ini pyproject.toml ./
COPY alembic ./alembic
COPY app ./app
COPY eval ./eval
COPY loadtest ./loadtest

# приложение работает от непривилегированного пользователя
RUN useradd --uid 1000 --create-home app \
    && mkdir -p /data/files /app/eval/results /app/eval/corpus \
    && chown -R app:app /data /app/eval /app/app/seed_data
USER app

EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=5 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/api/health', timeout=4)"

# один процесс: ограничение числа одновременных генераций (квота платформы) действует в пределах процесса
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1 --proxy-headers --forwarded-allow-ips '*'"]
