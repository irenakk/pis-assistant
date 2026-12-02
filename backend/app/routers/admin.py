"""Рабочее место преподавателя: база знаний, банк заданий, статистика обращений."""
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import get_settings
from ..db import get_session
from ..deps import teacher
from ..indexing.extract import EXTRACTORS
from ..llm.adapter import get_adapter
from ..models import Chunk, Course, DocStatus, Document, Option, Task, TaskKind, Topic, User
from ..services.stats import quality_report, teacher_stats

router = APIRouter(prefix='/api/admin', tags=['admin'])
MAX_UPLOAD = 30 * 1024 * 1024


async def _course_id(session: AsyncSession) -> int:
    return (await session.execute(select(Course.id).order_by(Course.id).limit(1))).scalar_one()


@router.get('/documents')
async def documents(_: User = Depends(teacher), session: AsyncSession = Depends(get_session)):
    rows = (await session.execute(
        select(Document, Topic.number, func.count(Chunk.id)).outerjoin(Topic, Topic.id == Document.topic_id)
        .outerjoin(Chunk, Chunk.document_id == Document.id).group_by(Document.id, Topic.number)
        .order_by(Document.id))).all()
    return [{'id': d.id, 'title': d.title, 'file_type': d.file_type, 'topic': num, 'status': d.status.value,
             'error': d.error, 'chunks': n} for d, num, n in rows]


@router.post('/documents')
async def upload(file: UploadFile = File(...), title: str = Form(''), topic_number: int | None = Form(None),
                 _: User = Depends(teacher), session: AsyncSession = Depends(get_session)):
    suffix = Path(file.filename or '').suffix.lower()
    if suffix not in EXTRACTORS:
        raise HTTPException(400, f'Поддерживаются форматы: {", ".join(sorted(EXTRACTORS))}')
    data = await file.read()
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, 'Файл больше 30 МБ')
    folder = Path(get_settings().files_dir)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f'{uuid.uuid4().hex}{suffix}'
    path.write_bytes(data)
    course_id = await _course_id(session)
    topic_id = None
    if topic_number:
        topic_id = (await session.execute(select(Topic.id).where(Topic.course_id == course_id,
                                                                  Topic.number == topic_number))).scalar_one_or_none()
    doc = Document(course_id=course_id, topic_id=topic_id, title=title or Path(file.filename).stem,
                   file_type=suffix.lstrip('.'), file_path=str(path), status=DocStatus.uploaded)
    session.add(doc)
    await session.commit()
    return {'id': doc.id, 'status': doc.status.value}


@router.post('/documents/{doc_id}/reindex')
async def reindex(doc_id: int, _: User = Depends(teacher), session: AsyncSession = Depends(get_session)):
    doc = await session.get(Document, doc_id)
    if doc is None:
        raise HTTPException(404, 'Документ не найден')
    doc.status, doc.error = DocStatus.uploaded, None
    await session.commit()
    return {'ok': True}


@router.delete('/documents/{doc_id}')
async def remove(doc_id: int, _: User = Depends(teacher), session: AsyncSession = Depends(get_session)):
    doc = await session.get(Document, doc_id)
    if doc is None:
        raise HTTPException(404, 'Документ не найден')
    Path(doc.file_path).unlink(missing_ok=True)
    await session.execute(delete(Document).where(Document.id == doc_id))
    await session.commit()
    return {'ok': True}


@router.get('/stats')
async def stats(_: User = Depends(teacher), session: AsyncSession = Depends(get_session)):
    return await teacher_stats(session, await _course_id(session))


@router.get('/quality')
async def quality(days: int = 30, _: User = Depends(teacher), session: AsyncSession = Depends(get_session)):
    """Показатели эксплуатации по неделям, моделям и версиям промпта (мониторинг)."""
    return await quality_report(session, days)


class OptionIn(BaseModel):
    text_or_area: str
    is_correct: bool = False
    explanation: str = ''


class TaskIn(BaseModel):
    topic_number: int
    kind: TaskKind = TaskKind.quiz
    notation: str | None = None
    set_title: str | None = None
    prompt: str = Field(min_length=5)
    image: str | None = None
    options: list[OptionIn] = Field(min_length=2)


@router.post('/tasks')
async def create_task(data: TaskIn, _: User = Depends(teacher), session: AsyncSession = Depends(get_session)):
    if sum(o.is_correct for o in data.options) != 1:
        raise HTTPException(400, 'Должен быть ровно один правильный вариант')
    topic_id = (await session.execute(select(Topic.id).where(Topic.number == data.topic_number))).scalar_one()
    task = Task(topic_id=topic_id, kind=data.kind, notation=data.notation,
                set_title=data.set_title or 'Дополнительный тест', prompt=data.prompt, image=data.image,
                options=[Option(**o.model_dump()) for o in data.options])
    session.add(task)
    await session.commit()
    return {'id': task.id}


@router.post('/tasks/draft')
async def draft_task(topic_number: int, _: User = Depends(teacher), session: AsyncSession = Depends(get_session)):
    """Черновик тестового вопроса по фрагментам темы; преподаватель проверяет его перед сохранением (ФТ-9)."""
    rows = (await session.execute(select(Chunk.text).join(Topic, Topic.id == Chunk.topic_id)
                                  .where(Topic.number == topic_number).order_by(func.random()).limit(3))).scalars()
    context = '\n\n'.join(rows)
    if not context:
        raise HTTPException(400, 'Для темы нет проиндексированных материалов')
    prompt = ('Составь один тестовый вопрос с четырьмя вариантами ответа строго по тексту ниже. Ровно один вариант '
              'верный. Верни только JSON: {"prompt": "...", "options": [{"text_or_area": "...", "is_correct": true, '
              '"explanation": "..."}]}\n\n' + context)
    data = await get_adapter().complete_json([{'role': 'system', 'content': 'Ты составляешь тесты. Ответ – JSON.'},
                                              {'role': 'user', 'content': prompt}])
    return {'topic_number': topic_number, 'kind': 'quiz', **data}
