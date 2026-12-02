"""Прогресс, серии занятий и достижения. Прогресс не хранится, а вычисляется по попыткам (3НФ)."""
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import Date, cast, distinct, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import (
    Achievement,
    AnswerSource,
    Attempt,
    Author,
    Chunk,
    Dialog,
    Message,
    MessageKind,
    Option,
    Task,
    TaskKind,
    Topic,
    UserAchievement,
)

TZ = ZoneInfo('Europe/Moscow')

ACHIEVEMENTS = [
    ('first_question', 'Первый вопрос', 'Задать помощнику первый вопрос'),
    ('curious', 'Любознательный', 'Задать 20 вопросов'),
    ('first_correct', 'Первые шаги', 'Впервые верно выполнить задание'),
    ('no_mistakes', 'Без ошибок', 'Выполнить 5 заданий подряд без ошибок'),
    ('critic', 'Критик', 'Оценить 5 ответов помощника'),
    ('streak3', 'Серия 3 дня', 'Заниматься 3 дня подряд'),
    ('streak7', 'Серия 7 дней', 'Заниматься 7 дней подряд'),
    ('topic_done', 'Тема пройдена', 'Выполнить все задания одной темы'),
    ('half_course', 'Половина курса', 'Выполнить все задания четырех тем'),
    ('course_done', 'Курс пройден', 'Выполнить все задания курса'),
    ('notation_expert', 'Знаток нотаций', 'Решить все задания «Найди ошибку»'),
    ('explorer', 'Исследователь', 'Задать вопросы по пяти разным темам'),
]


def streak_length(days: set[date], today: date) -> int:
    """Число подряд идущих дней занятий, заканчивающихся сегодня (или вчера, если сегодня занятий еще не было)."""
    cur = today if today in days else today - timedelta(days=1)
    n = 0
    while cur in days:
        n += 1
        cur -= timedelta(days=1)
    return n


def max_correct_run(results: list[bool]) -> int:
    best = run = 0
    for ok in results:
        run = run + 1 if ok else 0
        best = max(best, run)
    return best


async def topic_progress(session: AsyncSession, user_id: int, course_id: int) -> list[dict]:
    solved = (select(Option.task_id).join(Attempt, Attempt.option_id == Option.id)
              .where(Attempt.user_id == user_id, Option.is_correct.is_(True)).distinct().subquery())
    rows = (await session.execute(
        select(Topic.id, Topic.number, Topic.title, func.count(distinct(Task.id)), func.count(distinct(solved.c.task_id)))
        .outerjoin(Task, Task.topic_id == Topic.id).outerjoin(solved, solved.c.task_id == Task.id)
        .where(Topic.course_id == course_id).group_by(Topic.id).order_by(Topic.number))).all()
    return [{'topic_id': tid, 'number': num, 'title': title, 'tasks': total, 'solved': done,
             'percent': round(100 * done / total) if total else 0} for tid, num, title, total, done in rows]


async def activity_days(session: AsyncSession, user_id: int) -> set[date]:
    local = func.timezone('Europe/Moscow', Attempt.created_at)
    a = select(cast(local, Date)).where(Attempt.user_id == user_id)
    local_m = func.timezone('Europe/Moscow', Message.created_at)
    m = (select(cast(local_m, Date)).join(Dialog, Dialog.id == Message.dialog_id)
         .where(Dialog.user_id == user_id, Message.author == Author.student))
    return {d for (d,) in (await session.execute(a.union(m))).all()}


async def evaluate(session: AsyncSession, user_id: int, course_id: int) -> list[dict]:
    """Проверяет условия достижений и выдает новые. Возвращает список новых достижений."""
    have = set((await session.execute(select(Achievement.code).join(UserAchievement).where(
        UserAchievement.user_id == user_id))).scalars())
    questions = (await session.execute(select(func.count()).select_from(Message).join(Dialog).where(
        Dialog.user_id == user_id, Message.kind == MessageKind.question))).scalar_one()
    rated = (await session.execute(select(func.count()).select_from(Message).join(Dialog).where(
        Dialog.user_id == user_id, Message.rating.is_not(None)))).scalar_one()
    results = [ok for (ok,) in (await session.execute(
        select(Option.is_correct).join(Attempt, Attempt.option_id == Option.id)
        .where(Attempt.user_id == user_id).order_by(Attempt.id))).all()]
    progress = await topic_progress(session, user_id, course_id)
    done_topics = sum(1 for p in progress if p['tasks'] and p['solved'] == p['tasks'])
    fe_total = (await session.execute(select(func.count()).select_from(Task).where(
        Task.kind == TaskKind.find_error))).scalar_one()
    fe_solved = (await session.execute(select(func.count(distinct(Option.task_id))).join(
        Attempt, Attempt.option_id == Option.id).join(Task, Task.id == Option.task_id).where(
        Attempt.user_id == user_id, Option.is_correct.is_(True), Task.kind == TaskKind.find_error))).scalar_one()
    topics_asked = (await session.execute(select(func.count(distinct(Chunk.topic_id))).select_from(AnswerSource)
                                          .join(Chunk, Chunk.id == AnswerSource.chunk_id)
                                          .join(Message, Message.id == AnswerSource.message_id)
                                          .join(Dialog, Dialog.id == Message.dialog_id)
                                          .where(Dialog.user_id == user_id, AnswerSource.rank == 1))).scalar_one()
    streak = streak_length(await activity_days(session, user_id), datetime.now(TZ).date())
    rules = {
        'first_question': questions >= 1, 'curious': questions >= 20, 'first_correct': any(results),
        'no_mistakes': max_correct_run(results) >= 5, 'critic': rated >= 5, 'streak3': streak >= 3,
        'streak7': streak >= 7, 'topic_done': done_topics >= 1, 'half_course': done_topics >= 4,
        'course_done': bool(progress) and done_topics == len(progress), 'explorer': topics_asked >= 5,
        'notation_expert': fe_total > 0 and fe_solved == fe_total,
    }
    new_codes = [c for c, ok in rules.items() if ok and c not in have]
    awarded = []
    if new_codes:
        rows = (await session.execute(select(Achievement).where(Achievement.code.in_(new_codes)))).scalars().all()
        for a in rows:
            session.add(UserAchievement(user_id=user_id, achievement_id=a.id))
            awarded.append({'code': a.code, 'title': a.title})
        await session.commit()
    return awarded


async def summary(session: AsyncSession, user_id: int, course_id: int) -> dict:
    progress = await topic_progress(session, user_id, course_id)
    all_ach = (await session.execute(select(Achievement).order_by(Achievement.id))).scalars().all()
    got = dict((await session.execute(select(UserAchievement.achievement_id, UserAchievement.received_at).where(
        UserAchievement.user_id == user_id))).all())
    total_tasks = sum(p['tasks'] for p in progress)
    return {
        'topics': progress,
        'percent': round(100 * sum(p['solved'] for p in progress) / total_tasks) if total_tasks else 0,
        'streak': streak_length(await activity_days(session, user_id), datetime.now(TZ).date()),
        'achievements': [{'code': a.code, 'title': a.title, 'condition': a.condition, 'received': a.id in got,
                          'received_at': got[a.id].isoformat() if a.id in got else None} for a in all_ach],
    }
