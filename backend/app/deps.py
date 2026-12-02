"""Зависимости FastAPI: сессия БД, текущий пользователь, проверка роли."""
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from .db import get_session
from .models import Role, User
from .security import decode_token

bearer = HTTPBearer(auto_error=False)


async def current_user(cred: HTTPAuthorizationCredentials | None = Depends(bearer),
                       session: AsyncSession = Depends(get_session)) -> User:
    if cred is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, 'Требуется вход')
    try:
        payload = decode_token(cred.credentials)
    except Exception:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, 'Недействительный токен') from None
    user = await session.get(User, int(payload['sub']))
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, 'Пользователь не найден')
    return user


async def teacher(user: User = Depends(current_user)) -> User:
    if user.role != Role.teacher:
        raise HTTPException(status.HTTP_403_FORBIDDEN, 'Доступно только преподавателю')
    return user
