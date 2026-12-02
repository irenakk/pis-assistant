"""Оркестратор RAG: обработка вопроса студента (диаграмма последовательности, рисунок 12 главы 2)."""
import asyncio
import json
import logging
import time
from collections.abc import AsyncIterator

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import Settings
from ..models import AnswerSource, Author, Message, MessageKind
from . import guard, privacy, retriever
from .prompt import NO_ANSWER, PROMPT_VERSION, build_messages, cited_numbers

log = logging.getLogger('rag')


def sse(event: str, data: dict) -> str:
    return f'event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n'


async def _history(session: AsyncSession, dialog_id: int, limit: int) -> list[tuple[str, str]]:
    rows = (await session.execute(
        select(Message.author, Message.text).where(
            Message.dialog_id == dialog_id, Message.kind.in_([MessageKind.question, MessageKind.answer]))
        .order_by(Message.id.desc()).limit(limit))).all()
    return [(a.value, t) for a, t in reversed(rows)]


async def answer(session: AsyncSession, adapter, settings: Settings, dialog_id: int, course_id: int,
                 question: str) -> AsyncIterator[str]:
    """Генерирует события SSE: meta → token* → done."""
    started = time.monotonic()
    history = [(a, privacy.mask(t)) for a, t in await _history(session, dialog_id, settings.history_messages)]
    session.add(Message(dialog_id=dialog_id, author=Author.student, kind=MessageKind.question, text=question))
    outbound = privacy.mask(question)  # текст, который уходит платформе: эмбеддинг, классификатор, генерация
    # фиксация освобождает соединение с БД: ожидание квоты платформы и генерация не удерживают пул соединений
    await session.commit()

    first_token: list[float] = []  # время до первого фрагмента ответа, с
    gen: dict = {}                  # сведения адаптера о генерации: модель, рассуждения

    async def finish(kind: MessageKind, text: str, sources=(), cited=()):
        msg = Message(dialog_id=dialog_id, author=Author.assistant, kind=kind, text=text, model=gen.get('model'),
                      prompt_version=PROMPT_VERSION if gen else None,
                      ttft_ms=round(first_token[0] * 1000) if first_token else None,
                      duration_ms=round((time.monotonic() - started) * 1000))
        session.add(msg)
        await session.flush()
        for rank, f in enumerate(sources, start=1):
            session.add(AnswerSource(message_id=msg.id, chunk_id=f.chunk_id, rank=rank, similarity=f.similarity))
        await session.commit()
        log.info(json.dumps({'event': 'answer', 'kind': kind.value, 'prompt': PROMPT_VERSION,
                             'fragments': len(sources), 'seconds': round(time.monotonic() - started, 3)}))
        return sse('done', {'message_id': msg.id, 'kind': kind.value, 'cited': list(cited)})

    # 1. фильтр запросов: правила, затем классификация моделью (параллельно с вычислением эмбеддинга вопроса)
    verdict, level, query_vec = guard.check(question, settings.max_question_chars), 'rules', None
    if verdict.allowed and settings.guard_llm:
        model = settings.model_uri(settings.guard_model) if settings.guard_model else None
        category, vecs = await asyncio.gather(guard.classify(adapter, model, outbound),
                                              adapter.embed([outbound], kind='query'))
        verdict, level, query_vec = guard.combine(verdict, category), 'llm', vecs[0]
    if not verdict.allowed:
        yield sse('meta', {'kind': 'refusal', 'reason': verdict.reason, 'guard': level, 'sources': []})
        yield sse('token', {'t': verdict.message})
        yield await finish(MessageKind.refusal, verdict.message)
        return

    # 2. эмбеддинг вопроса и гибридный поиск
    if query_vec is None:
        query_vec = (await adapter.embed([outbound], kind='query'))[0]
    fragments = await retriever.search(session, outbound, query_vec, course_id, settings)
    await session.commit()  # завершение читающей транзакции до обращения к модели
    if not fragments:
        yield sse('meta', {'kind': 'no_answer', 'sources': [], 'tutor_mode': verdict.tutor_mode})
        yield sse('token', {'t': NO_ANSWER})
        yield await finish(MessageKind.no_answer, NO_ANSWER)
        return

    # 3. генерация ответа потоком
    sources = [{'n': i, 'chunk_id': f.chunk_id, 'document': f.document, 'section': f.section, 'page': f.page,
                'topic_id': f.topic_id, 'similarity': round(f.similarity, 3)} for i, f in enumerate(fragments, start=1)]
    yield sse('meta', {'kind': 'answer', 'sources': sources, 'tutor_mode': verdict.tutor_mode})
    messages = build_messages(outbound, fragments, history, verdict.tutor_mode)
    parts: list[str] = []
    try:
        async for delta in adapter.stream_chat(messages, info=gen):
            if not first_token:
                first_token.append(time.monotonic() - started)
            parts.append(delta)
            yield sse('token', {'t': delta})
    except Exception as e:  # сбой платформы: сообщаем студенту, сохраняем вопрос для преподавателя
        log.exception('generation failed')
        yield sse('error', {'detail': 'Модель временно недоступна, попробуйте позже.'})
        yield await finish(MessageKind.no_answer, 'Ответ не получен: модель временно недоступна. ' + str(e)[:100])
        return

    text = ''.join(parts).strip()
    if text.startswith(NO_ANSWER[:40]):
        yield await finish(MessageKind.no_answer, text)
        return
    ok, bad = cited_numbers(text, len(fragments))
    if bad:
        log.warning(json.dumps({'event': 'bad_citations', 'numbers': bad}))
    yield await finish(MessageKind.answer, text, fragments, ok)
