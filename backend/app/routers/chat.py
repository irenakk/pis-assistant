"""Диалог с помощником: вопросы с потоковым ответом (SSE), история, оценка ответа."""
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import get_settings
from ..db import get_session, sessionmaker
from ..deps import current_user
from ..llm.adapter import get_adapter
from ..models import AnswerSource, Author, Chunk, Course, Dialog, Document, Message, User
from ..rag import orchestrator
from ..services import progress

router = APIRouter(prefix='/api/chat', tags=['chat'])


class QuestionIn(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    course_id: int | None = None


class RatingIn(BaseModel):
    value: int = Field(ge=-1, le=1)


async def _own_dialog(session: AsyncSession, dialog_id: int, user: User) -> Dialog:
    dialog = await session.get(Dialog, dialog_id)
    if dialog is None or dialog.user_id != user.id:
        raise HTTPException(404, 'Диалог не найден')
    return dialog


@router.post('/dialogs')
async def new_dialog(user: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    dialog = Dialog(user_id=user.id)
    session.add(dialog)
    await session.commit()
    return {'id': dialog.id}


@router.get('/dialogs')
async def list_dialogs(user: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    preview = (select(Message.text).where(Message.dialog_id == Dialog.id, Message.author == Author.student)
               .order_by(Message.id).limit(1).correlate(Dialog).scalar_subquery())
    rows = (await session.execute(
        select(Dialog.id, Dialog.started_at, preview).where(Dialog.user_id == user.id)
        .order_by(Dialog.id.desc()).limit(30))).all()
    return [{'id': i, 'started_at': started.isoformat(), 'preview': (text or '').strip()[:80]}
            for i, started, text in rows]


@router.get('/dialogs/{dialog_id}/messages')
async def messages(dialog_id: int, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    await _own_dialog(session, dialog_id, user)
    msgs = (await session.execute(select(Message).where(Message.dialog_id == dialog_id).order_by(Message.id)))
    out = []
    for m in msgs.scalars():
        src = (await session.execute(
            select(AnswerSource.rank, Document.title, Chunk.section, Chunk.page, Chunk.topic_id)
            .join(Chunk, Chunk.id == AnswerSource.chunk_id).join(Document, Document.id == Chunk.document_id)
            .where(AnswerSource.message_id == m.id).order_by(AnswerSource.rank))).all()
        out.append({'id': m.id, 'author': m.author.value, 'kind': m.kind.value, 'text': m.text, 'rating': m.rating,
                    'sources': [{'n': r, 'document': t, 'section': s, 'page': p, 'topic_id': tp}
                                for r, t, s, p, tp in src]})
    return out


@router.post('/dialogs/{dialog_id}/ask')
async def ask(dialog_id: int, data: QuestionIn, user: User = Depends(current_user),
              session: AsyncSession = Depends(get_session)):
    await _own_dialog(session, dialog_id, user)
    course_id = data.course_id or (await session.execute(select(Course.id).order_by(Course.id).limit(1))).scalar_one()
    settings, adapter, user_id = get_settings(), get_adapter(), user.id
    await session.close()  # соединение запроса не удерживается на время потоковой передачи

    async def stream():
        async with sessionmaker()() as s:  # отдельная сессия живет все время потоковой передачи
            async for event in orchestrator.answer(s, adapter, settings, dialog_id, course_id, data.question):
                yield event
            new = await progress.evaluate(s, user_id, course_id)
            if new:
                yield orchestrator.sse('achievements', {'new': new})

    return StreamingResponse(stream(), media_type='text/event-stream',
                             headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'})


@router.post('/messages/{message_id}/rating')
async def rate(message_id: int, data: RatingIn, user: User = Depends(current_user),
               session: AsyncSession = Depends(get_session)):
    msg = await session.get(Message, message_id)
    if msg is None or msg.author != Author.assistant:
        raise HTTPException(404, 'Сообщение не найдено')
    await _own_dialog(session, msg.dialog_id, user)
    msg.rating = data.value or None
    await session.commit()
    return {'ok': True}
