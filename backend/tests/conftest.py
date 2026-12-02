"""Общие фикстуры: тестовая БД PostgreSQL+pgvector, имитатор модели, клиент API."""
import asyncio
import os
import tempfile
from pathlib import Path

import asyncpg
import pytest

TEST_DB = os.environ.get('TEST_DATABASE_URL', 'postgresql+asyncpg://postgres@localhost:5433/pis_test')
os.environ.update({
    'DATABASE_URL': TEST_DB, 'LLM_PROVIDER': 'fake', 'JWT_SECRET': 'test-secret-key-for-pytest-0123456789',
    'EMBED_DIM': '256',
    'MIN_SIMILARITY': '0.2', 'TOPIC_THRESHOLD': '0.05', 'TEACHER_LOGIN': 'teacher', 'TEACHER_PASSWORD': 'teacher-pass',
    'FILES_DIR': tempfile.mkdtemp(prefix='pis-files-'),
})

import httpx  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402

from app import db  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.llm.adapter import FakeAdapter, set_adapter  # noqa: E402
from app.main import app  # noqa: E402
from app.seed import seed  # noqa: E402

BACKEND = Path(__file__).resolve().parents[1]
CORPUS = Path(__file__).parent / 'data'


async def _recreate_database() -> None:
    url = TEST_DB.replace('postgresql+asyncpg', 'postgresql')
    base, name = url.rsplit('/', 1)
    conn = await asyncpg.connect(base + '/postgres')
    await conn.execute(f'DROP DATABASE IF EXISTS {name} WITH (FORCE)')
    await conn.execute(f'CREATE DATABASE {name}')
    await conn.close()


@pytest.fixture(scope='session', autouse=True)
async def database():
    await _recreate_database()
    cfg = Config(str(BACKEND / 'alembic.ini'))
    cfg.set_main_option('script_location', str(BACKEND / 'alembic'))
    await asyncio.to_thread(command.upgrade, cfg, 'head')  # схема создается той же миграцией, что и в эксплуатации
    set_adapter(FakeAdapter(get_settings()))
    async with db.sessionmaker()() as session:
        await seed(session, 'teacher', 'teacher-pass')
    yield
    await db.dispose()


@pytest.fixture(scope='session')
async def client(database):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url='http://test') as c:
        yield c


async def auth_headers(client, login: str, password: str = 'student-pass', register: bool = True) -> dict:
    if register:
        r = await client.post('/api/auth/register', json={'login': login, 'password': password, 'consent': True})
        assert r.status_code == 200, r.text
        token = r.json()['token']
    else:
        r = await client.post('/api/auth/login', json={'login': login, 'password': password})
        assert r.status_code == 200, r.text
        token = r.json()['token']
    return {'Authorization': f'Bearer {token}'}


@pytest.fixture(scope='session')
async def teacher_headers(client):
    return await auth_headers(client, 'teacher', 'teacher-pass', register=False)


@pytest.fixture(scope='session')
async def indexed_corpus(client, teacher_headers):
    """Загружает учебные материалы через API и индексирует их обработчиком (как в эксплуатации)."""
    from app.indexing.worker import process_next
    for f in sorted(CORPUS.iterdir()):
        with f.open('rb') as fh:
            r = await client.post('/api/admin/documents', headers=teacher_headers,
                                  files={'file': (f.name, fh)}, data={'title': f.stem})
        assert r.status_code == 200, r.text
    while await process_next():
        pass
    return (await client.get('/api/admin/documents', headers=teacher_headers)).json()


def parse_sse(body: str) -> list[tuple[str, dict]]:
    import json
    events = []
    for block in body.strip().split('\n\n'):
        lines = dict(line.split(': ', 1) for line in block.splitlines() if ': ' in line)
        if 'event' in lines:
            events.append((lines['event'], json.loads(lines['data'])))
    return events
