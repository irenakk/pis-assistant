"""Обезличенная статистика обращений для преподавателя (функция A4 модели IDEF0)."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import Date, case, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from ..models import (
    AnswerSource,
    AnswerType,
    Attempt,
    AttemptOption,
    Author,
    Chunk,
    Dialog,
    Message,
    MessageKind,
    Option,
    Task,
    TaskKind,
    Topic,
)
from ..rag.privacy import mask

TZ = ZoneInfo('Europe/Moscow')


async def teacher_stats(session: AsyncSession, course_id: int, weeks: int = 8) -> dict:
    count = lambda *cond: select(func.count()).select_from(Message).where(*cond)  # noqa: E731
    questions = (await session.execute(count(Message.kind == MessageKind.question))).scalar_one()
    answers = (await session.execute(count(Message.kind == MessageKind.answer))).scalar_one()
    no_answer = (await session.execute(count(Message.kind == MessageKind.no_answer))).scalar_one()
    refusals = (await session.execute(count(Message.kind == MessageKind.refusal))).scalar_one()
    rated = (await session.execute(count(Message.rating.is_not(None)))).scalar_one()
    helpful = (await session.execute(count(Message.rating == 1))).scalar_one()
    students = (await session.execute(
        select(func.count(func.distinct(Dialog.user_id))).select_from(Message)
        .join(Dialog, Dialog.id == Message.dialog_id)
        .where(Message.kind == MessageKind.question))).scalar_one()

    today = datetime.now(TZ).date()
    day_start = today - timedelta(days=29)
    day = cast(func.timezone('Europe/Moscow', Message.created_at), Date)
    per_day_rows = (await session.execute(
        select(day, func.count()).where(Message.kind == MessageKind.question, day >= day_start)
        .group_by(day))).all()
    by_day = {(d.date() if isinstance(d, datetime) else d): c for d, c in per_day_rows}
    per_day = [{'day': (day_start + timedelta(days=i)).isoformat(),
                'count': int(by_day.get(day_start + timedelta(days=i), 0))} for i in range(30)]

    since = datetime.now(TZ) - timedelta(weeks=weeks)
    week = func.date_trunc('week', func.timezone('Europe/Moscow', Message.created_at))
    per_week = (await session.execute(
        select(cast(week, Date), func.count()).where(Message.kind == MessageKind.question, Message.created_at >= since)
        .group_by(week).order_by(week))).all()

    asked = (await session.execute(
        select(Topic.id, func.count(AnswerSource.message_id)).select_from(Topic)
        .outerjoin(Chunk, Chunk.topic_id == Topic.id)
        .outerjoin(AnswerSource, (AnswerSource.chunk_id == Chunk.id) & (AnswerSource.rank == 1))
        .where(Topic.course_id == course_id).group_by(Topic.id))).all()
    asked_by = {topic_id: n for topic_id, n in asked}
    practiced = (await session.execute(
        select(Task.topic_id, Task.kind, func.count(), func.count().filter(Attempt.is_correct.is_(True)))
        .select_from(Attempt).join(Task, Task.id == Attempt.task_id)
        .join(Topic, Topic.id == Task.topic_id).where(Topic.course_id == course_id)
        .group_by(Task.topic_id, Task.kind))).all()
    practice: dict[tuple[int, str], tuple[int, int]] = {}
    for topic_id, kind, total, correct in practiced:
        practice[(topic_id, kind.value if isinstance(kind, TaskKind) else str(kind))] = (total, correct)
    course_topics = (await session.execute(
        select(Topic.id, Topic.number, Topic.title).where(Topic.course_id == course_id).order_by(Topic.number))).all()
    topics = []
    for topic_id, number, title in course_topics:
        quiz_n, quiz_ok = practice.get((topic_id, TaskKind.quiz.value), (0, 0))
        find_n, find_ok = practice.get((topic_id, TaskKind.find_error.value), (0, 0))
        topics.append({'number': number, 'title': title, 'questions': int(asked_by.get(topic_id, 0)),
                       'quiz': int(quiz_n), 'quiz_correct': int(quiz_ok),
                       'find_error': int(find_n), 'find_error_correct': int(find_ok)})
    # вопрос студента, на который помощник ответил «нет ответа»: предыдущее сообщение того же диалога
    q = aliased(Message)
    prev_id = (select(func.max(q.id)).where(q.dialog_id == Message.dialog_id, q.id < Message.id,
                                             q.author == Author.student).correlate(Message).scalar_subquery())
    unanswered = (await session.execute(
        select(Message.created_at, select(q.text).where(q.id == prev_id).scalar_subquery())
        .where(Message.kind == MessageKind.no_answer).order_by(Message.id.desc()).limit(20))).all()

    return {
        'questions': questions, 'answers': answers, 'no_answer': no_answer, 'refusals': refusals,
        'rated': rated, 'students': students,
        'helpful_share': round(helpful / rated, 3) if rated else None,
        'per_day': per_day,
        'per_week': [{'week': w.isoformat(), 'count': c} for w, c in per_week],
        'top_topics': [{'number': t['number'], 'title': t['title'], 'count': t['questions']}
                       for t in topics if t['questions']][:5],
        'topics': topics,
        'unanswered': [{'date': d.astimezone(TZ).date().isoformat(), 'question': text} for d, text in unanswered],
        'practice': await practice_stats(session, course_id),
    }


async def practice_stats(session: AsyncSession, course_id: int) -> dict:
    """Самопроверка: итоги по способам ответа, самые трудные вопросы тестов с частым неверным выбором
    и ответы своими словами, которые модель не засчитала (для контроля автоматической проверки)."""
    in_course = (Topic.id == Task.topic_id) & (Topic.course_id == course_id)
    # способ ответа определяется по попытке: вопросы зачета и экзамена до миграции 0006 решались выбором варианта
    kind = case((Task.kind == TaskKind.find_error, 'find_error'), (Attempt.answer_text.is_not(None), 'text'),
                (Task.answer_type == AnswerType.multi, 'multi'), else_='single')
    rows = (await session.execute(
        select(kind, func.count(), func.count().filter(Attempt.is_correct.is_(True)), func.avg(Attempt.score))
        .select_from(Attempt).join(Task, Task.id == Attempt.task_id).join(Topic, in_course).group_by(kind))).all()
    by_kind = {k: (0, 0, None) for k in ('single', 'multi', 'text', 'find_error')}
    for key, total, correct, avg_score in rows:
        by_kind[key] = (total, correct, round(float(avg_score), 3) if avg_score is not None else None)
    by_type = [{'kind': k, 'attempts': n, 'correct': ok, 'avg_score': avg} for k, (n, ok, avg) in by_kind.items()]

    per_task = (await session.execute(
        select(Task.id, Task.prompt, Task.answer_type, func.count(), func.count().filter(Attempt.is_correct.is_(True)),
               func.avg(Attempt.score))
        .select_from(Attempt).join(Task, Task.id == Attempt.task_id).join(Topic, in_course)
        .where(Task.kind == TaskKind.quiz).group_by(Task.id))).all()
    hard = sorted((r for r in per_task if r[4] < r[3]), key=lambda r: (r[4] / r[3], -r[3], r[0]))[:5]
    picks: dict[int, tuple[str, int]] = {}
    if hard:
        wrong = (await session.execute(
            select(Option.task_id, Option.text_or_area, func.count()).select_from(AttemptOption)
            .join(Option, Option.id == AttemptOption.option_id)
            .where(Option.is_correct.is_(False), Option.task_id.in_([r[0] for r in hard]))
            .group_by(Option.task_id, Option.id, Option.text_or_area)
            .order_by(func.count().desc(), Option.id))).all()
        for task_id, text, n in wrong:
            picks.setdefault(task_id, (text, n))
    hardest = [{'prompt': prompt, 'answer_type': AnswerType(answer_type).value, 'attempts': total, 'correct': correct,
                'common_wrong': picks.get(task_id, (None, 0))[0], 'common_wrong_count': picks.get(task_id, (None, 0))[1],
                'avg_score': round(float(avg_score), 3) if avg_score is not None else None}
               for task_id, prompt, answer_type, total, correct, avg_score in hard]

    rejected = (await session.execute(
        select(Attempt.created_at, Task.prompt, Attempt.answer_text, Attempt.score)
        .join(Task, Task.id == Attempt.task_id).join(Topic, in_course)
        .where(Task.answer_type == AnswerType.text, Attempt.is_correct.is_(False), Attempt.answer_text.is_not(None))
        .order_by(Attempt.id.desc()).limit(20))).all()
    return {
        'by_type': by_type,
        'hardest': hardest,
        'rejected_text': [{'date': d.astimezone(TZ).date().isoformat(), 'question': prompt, 'answer': mask(text),
                           'score': score} for d, prompt, text, score in rejected],
    }


async def quality_report(session: AsyncSession, days: int = 30) -> list[dict]:
    """Показатели эксплуатации по версиям модели и промпта: доля ответов «нет ответа», оценки студентов,
    время до первого фрагмента ответа (медиана и 95-й процентиль)."""
    since = datetime.now(TZ) - timedelta(days=days)
    week = cast(func.date_trunc('week', func.timezone('Europe/Moscow', Message.created_at)), Date)
    ttft = Message.ttft_ms
    rows = (await session.execute(
        select(week, Message.model, Message.prompt_version,
               func.count().filter(Message.kind == MessageKind.answer),
               func.count().filter(Message.kind == MessageKind.no_answer),
               func.count().filter(Message.kind == MessageKind.refusal),
               func.count().filter(Message.rating == 1), func.count().filter(Message.rating.is_not(None)),
               func.percentile_cont(0.5).within_group(ttft), func.percentile_cont(0.95).within_group(ttft),
               func.avg(case((Message.kind == MessageKind.answer, Message.duration_ms))))
        .where(Message.author == Author.assistant, Message.created_at >= since)
        .group_by(week, Message.model, Message.prompt_version).order_by(week))).all()
    out = []
    for w, model, prompt, answers, no_answer, refusals, helpful, rated, p50, p95, duration in rows:
        total = answers + no_answer + refusals
        out.append({'week': w.isoformat(), 'model': model, 'prompt_version': prompt, 'answers': answers,
                    'no_answer_share': round(no_answer / total, 3) if total else None, 'refusals': refusals,
                    'helpful_share': round(helpful / rated, 3) if rated else None,
                    'ttft_p50_ms': round(p50) if p50 is not None else None,
                    'ttft_p95_ms': round(p95) if p95 is not None else None,
                    'duration_avg_ms': round(duration) if duration is not None else None})
    return out
