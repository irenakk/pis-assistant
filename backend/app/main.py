"""Точка входа API-сервера (FastAPI)."""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from . import db
from .config import get_settings
from .routers import admin, auth, chat, progress, tasks
from .seed import STATIC_DIR, seed

logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(name)s %(message)s')


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = get_settings()
    async with db.sessionmaker()() as session:
        await seed(session, s.teacher_login, s.teacher_password)
    yield
    await db.dispose()


app = FastAPI(title='Интерактивный помощник по курсу «Проектирование информационных систем»', version='1.0.0',
              lifespan=lifespan)
for r in (auth.router, chat.router, tasks.router, progress.router, admin.router):
    app.include_router(r)
STATIC_DIR.mkdir(parents=True, exist_ok=True)
app.mount('/api/static', StaticFiles(directory=STATIC_DIR), name='static')


@app.get('/api/health')
async def health():
    async with db.sessionmaker()() as session:
        await session.execute(text('select 1'))
    s = get_settings()
    return {'status': 'ok', 'provider': s.llm_provider, 'chat_model': s.model_uri(s.chat_model)}
