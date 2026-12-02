"""Прогресс студента и справочник тем курса."""
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import get_session
from ..deps import current_user
from ..models import Course, Topic, User
from ..services import progress

router = APIRouter(prefix='/api', tags=['progress'])


@router.get('/course')
async def course(user: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    c = (await session.execute(select(Course).order_by(Course.id).limit(1))).scalar_one()
    topics = (await session.execute(select(Topic).where(Topic.course_id == c.id).order_by(Topic.number))).scalars()
    return {'id': c.id, 'title': c.title, 'program': c.program,
            'topics': [{'id': t.id, 'number': t.number, 'title': t.title} for t in topics]}


@router.get('/progress')
async def my_progress(user: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    course_id = (await session.execute(select(Course.id).order_by(Course.id).limit(1))).scalar_one()
    return await progress.summary(session, user.id, course_id)
