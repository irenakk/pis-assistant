"""Самопроверка: тесты и задания «Найди ошибку». Оценивание детерминированное, модель – только для пояснений
и проверки ответа в свободной форме по эталону преподавателя."""
import hashlib

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import get_settings
from ..db import get_session, sessionmaker
from ..deps import current_user
from ..llm.adapter import get_adapter
from ..models import AnswerType, Attempt, Course, Option, Task, TaskKind, TaskSection, Topic, User
from ..rag import retriever
from ..rag.orchestrator import sse
from ..rag.prompt import NO_ANSWER, SYSTEM
from ..services import progress
from ..services.grading import grade_text_answer

router = APIRouter(prefix='/api/tasks', tags=['tasks'])


class AttemptIn(BaseModel):
    option_id: int


class MultiAttemptIn(BaseModel):
    option_ids: list[int] = Field(min_length=1, max_length=8)


class TextAttemptIn(BaseModel):
    answer_text: str = Field(min_length=1, max_length=4000)


def task_out(t: Task, solved: bool = False) -> dict:
    # устойчивое перемешивание вариантов, чтобы правильный ответ не стоял всегда первым
    opts = sorted(t.options, key=lambda o: hashlib.md5(f'{t.id}:{o.id}'.encode()).hexdigest())
    return {'id': t.id, 'topic_id': t.topic_id, 'kind': t.kind.value, 'answer_type': t.answer_type.value,
            'notation': t.notation, 'section': t.section.value, 'set_title': t.set_title, 'prompt': t.prompt,
            'solved': solved, 'image': f'/api/static/{t.image}' if t.image else None,
            'options': [{'id': o.id, 'text_or_area': o.text_or_area} for o in opts]}


async def _solved_ids(session: AsyncSession, user_id: int) -> set[int]:
    rows = await session.execute(select(Attempt.task_id).where(Attempt.user_id == user_id,
                                                              Attempt.is_correct.is_(True)).distinct())
    return set(rows.scalars())


async def _course_id(session: AsyncSession, task: Task) -> int:
    return (await session.execute(select(Topic.course_id).where(Topic.id == task.topic_id))).scalar_one()


async def _finish(session: AsyncSession, user_id: int, course_id: int) -> list[dict]:
    return await progress.evaluate(session, user_id, course_id)


@router.get('')
async def list_tasks(topic_id: int | None = None, kind: TaskKind | None = None, section: TaskSection | None = None,
                     user: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    from sqlalchemy.orm import selectinload
    q = select(Task).options(selectinload(Task.options)).order_by(Task.id)
    if topic_id:
        q = q.where(Task.topic_id == topic_id)
    if kind:
        q = q.where(Task.kind == kind)
    if section:
        q = q.where(Task.section == section)
    solved = await _solved_ids(session, user.id)
    return [task_out(t, t.id in solved) for t in (await session.execute(q)).scalars()]


@router.post('/{task_id}/attempt')
async def attempt(task_id: int, data: AttemptIn, user: User = Depends(current_user),
                  session: AsyncSession = Depends(get_session)):
    option = await session.get(Option, data.option_id)
    task = await session.get(Task, task_id)
    if option is None or option.task_id != task_id or task is None:
        raise HTTPException(404, 'Вариант не найден')
    if task.answer_type != AnswerType.single:
        raise HTTPException(400, 'Для этого вопроса используйте другой способ ответа')
    session.add(Attempt(user_id=user.id, task_id=task_id, options=[option], is_correct=option.is_correct))
    await session.commit()
    correct = (await session.execute(select(Option).where(Option.task_id == task_id, Option.is_correct.is_(True))
                                     )).scalars().first()
    new = await _finish(session, user.id, await _course_id(session, task))
    return {'correct': option.is_correct, 'correct_option_id': correct.id if correct else None,
            'explanation': option.explanation or (correct.explanation if correct else ''), 'achievements': new}


@router.post('/{task_id}/attempt-multi')
async def attempt_multi(task_id: int, data: MultiAttemptIn, user: User = Depends(current_user),
                        session: AsyncSession = Depends(get_session)):
    """Ответ с выбором нескольких правильных вариантов: засчитывается только полное совпадение набора."""
    task = await session.get(Task, task_id)
    if task is None:
        raise HTTPException(404, 'Задание не найдено')
    if task.answer_type != AnswerType.multi:
        raise HTTPException(400, 'Вопрос не предполагает несколько правильных вариантов')
    rows = (await session.execute(select(Option).where(Option.task_id == task_id))).scalars().all()
    by_id = {o.id: o for o in rows}
    if any(i not in by_id for i in data.option_ids):
        raise HTTPException(404, 'Вариант не найден')
    selected = set(data.option_ids)
    correct_ids = {o.id for o in rows if o.is_correct}
    correct = selected == correct_ids
    session.add(Attempt(user_id=user.id, task_id=task_id, options=[by_id[i] for i in sorted(selected)],
                        is_correct=correct))
    await session.commit()
    right = [o for o in rows if o.is_correct]
    explanation = 'Верные варианты: ' + '; '.join(
        f'{o.text_or_area.rstrip(".")}{f" — {o.explanation.rstrip(".")}" if o.explanation else ""}'
        for o in right) + '.'
    new = await _finish(session, user.id, await _course_id(session, task))
    return {'correct': correct, 'correct_option_ids': sorted(correct_ids), 'explanation': explanation,
            'achievements': new}


@router.post('/{task_id}/attempt-text')
async def attempt_text(task_id: int, data: TextAttemptIn, user: User = Depends(current_user),
                       session: AsyncSession = Depends(get_session)):
    """Ответ в свободной форме: модель сравнивает его с эталоном преподавателя по смыслу."""
    task = await session.get(Task, task_id)
    if task is None:
        raise HTTPException(404, 'Задание не найдено')
    if task.answer_type != AnswerType.text or not task.reference_answer:
        raise HTTPException(400, 'Вопрос не предполагает ответа в свободной форме')
    course_id, reference, question = await _course_id(session, task), task.reference_answer, task.prompt
    await session.close()  # соединение не удерживается на время обращения к модели
    score, feedback, correct = await grade_text_answer(question, reference, data.answer_text)
    async with sessionmaker()() as s:
        s.add(Attempt(user_id=user.id, task_id=task_id, answer_text=data.answer_text, score=score,
                      is_correct=correct, feedback=feedback))
        await s.commit()
        new = await progress.evaluate(s, user.id, course_id)
    return {'correct': correct, 'score': score, 'feedback': feedback, 'reference_answer': reference,
            'explanation': feedback, 'correct_option_ids': [], 'achievements': new}


@router.post('/{task_id}/explain')
async def explain(task_id: int, data: AttemptIn, user: User = Depends(current_user),
                  session: AsyncSession = Depends(get_session)):
    from sqlalchemy.orm import selectinload
    task = (await session.execute(select(Task).options(selectinload(Task.options)).where(Task.id == task_id)
                                  )).scalar_one_or_none()
    if task is None:
        raise HTTPException(404, 'Задание не найдено')
    chosen = next((o for o in task.options if o.id == data.option_id), None)
    correct = next((o for o in task.options if o.is_correct), None)
    if chosen is None or correct is None:
        raise HTTPException(404, 'Вариант не найден')
    settings, adapter = get_settings(), get_adapter()
    course_id = (await session.execute(select(Course.id).join(Topic).where(Topic.id == task.topic_id))).scalar_one()
    query = f'{task.prompt} {correct.explanation}'
    await session.close()  # соединение запроса не удерживается на время потоковой передачи

    async def stream():
        async with sessionmaker()() as s:
            vec = (await adapter.embed([query], kind='query'))[0]
            frags = await retriever.search(s, query, vec, course_id, settings)
        if not frags:  # пояснение преподавателя без участия модели
            yield sse('token', {'t': correct.explanation or NO_ANSWER})
            yield sse('done', {})
            return
        blocks = '\n'.join(f'[{i}] {f.label()}\n{f.text}' for i, f in enumerate(frags, start=1))
        user_msg = (f'<fragments>\n{blocks}\n</fragments>\n\nЗадание: {task.prompt}\n'
                    f'Ответ студента: {"верный" if chosen.is_correct else "неверный"}.\n'
                    f'Пояснение преподавателя: {correct.explanation}\n'
                    'Объясни подробнее, почему правильный ответ именно такой, опираясь на фрагменты. '
                    'Не более 150 слов.')
        msgs = [{'role': 'system', 'content': SYSTEM.format(no_answer=NO_ANSWER)}, {'role': 'user', 'content': user_msg}]
        async for delta in adapter.stream_chat(msgs):
            yield sse('token', {'t': delta})
        yield sse('done', {'sources': [{'n': i, 'document': f.document, 'page': f.page}
                                       for i, f in enumerate(frags, start=1)]})

    return StreamingResponse(stream(), media_type='text/event-stream', headers={'Cache-Control': 'no-cache'})
