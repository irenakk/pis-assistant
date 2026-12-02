"""Регистрация и вход. Хранится минимальный состав персональных данных (решение ADR-005)."""
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import get_session
from ..deps import current_user
from ..models import Role, User
from ..security import create_token, hash_password, verify_password

router = APIRouter(prefix='/api/auth', tags=['auth'])


class RegisterIn(BaseModel):
    login: str = Field(min_length=3, max_length=64, pattern=r'^[A-Za-z0-9_.-]+$')
    password: str = Field(min_length=8, max_length=128)
    consent: bool


class LoginIn(BaseModel):
    login: str
    password: str


class TokenOut(BaseModel):
    token: str
    role: str
    login: str


@router.post('/register', response_model=TokenOut)
async def register(data: RegisterIn, session: AsyncSession = Depends(get_session)):
    if not data.consent:
        raise HTTPException(400, 'Нужно согласие на обработку персональных данных')
    if (await session.execute(select(User).where(User.login == data.login))).scalar_one_or_none():
        raise HTTPException(409, 'Логин уже занят')
    user = User(login=data.login, password_hash=hash_password(data.password), role=Role.student,
                consent_at=datetime.now(UTC))
    session.add(user)
    await session.commit()
    return TokenOut(token=create_token(user.id, user.role.value), role=user.role.value, login=user.login)


@router.post('/login', response_model=TokenOut)
async def login(data: LoginIn, session: AsyncSession = Depends(get_session)):
    user = (await session.execute(select(User).where(User.login == data.login))).scalar_one_or_none()
    if user is None or not verify_password(data.password, user.password_hash):
        raise HTTPException(401, 'Неверный логин или пароль')
    return TokenOut(token=create_token(user.id, user.role.value), role=user.role.value, login=user.login)


@router.get('/me', response_model=TokenOut)
async def me(user: User = Depends(current_user)):
    return TokenOut(token='', role=user.role.value, login=user.login)
