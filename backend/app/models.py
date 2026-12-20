"""ORM-модели. Соответствуют логической модели данных.

Физический уровень добавляет к логической модели:
- атрибут Message.kind (ответ, нет ответа, отказ) для учета вопросов без ответа;
- атрибут Document.topic_id (тема документа, если документ посвящен одной теме)
  и Document.embed_model (модель, которой проиндексирован документ);
- вычисляемый столбец Chunk.tsv для полнотекстового поиска.
"""
import enum
from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Computed,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from .config import get_settings

EMBED_DIM = get_settings().embed_dim


class Base(DeclarativeBase):
    pass


class Role(enum.StrEnum):
    student = 'student'
    teacher = 'teacher'


class DocStatus(enum.StrEnum):
    uploaded = 'uploaded'
    indexing = 'indexing'
    indexed = 'indexed'
    error = 'error'


class Author(enum.StrEnum):
    student = 'student'
    assistant = 'assistant'


class MessageKind(enum.StrEnum):
    question = 'question'
    answer = 'answer'
    no_answer = 'no_answer'
    refusal = 'refusal'


class TaskKind(enum.StrEnum):
    quiz = 'quiz'
    find_error = 'find_error'


class AnswerType(enum.StrEnum):
    """Способ ответа на тестовый вопрос: один вариант, несколько вариантов или свободный текст."""
    single = 'single'
    multi = 'multi'
    text = 'text'


class TaskSection(enum.StrEnum):
    """Раздел тестов: вопросы по теме курса, подготовка к зачету, вопросы к экзамену."""
    topic = 'topic'
    credit = 'credit'
    exam = 'exam'


def _enum(e):
    return Enum(e, name=e.__name__.lower(), values_callable=lambda x: [i.value for i in x])


class User(Base):
    __tablename__ = 'users'
    id: Mapped[int] = mapped_column(primary_key=True)
    login: Mapped[str] = mapped_column(String(64), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[Role] = mapped_column(_enum(Role), default=Role.student)
    consent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Course(Base):
    __tablename__ = 'courses'
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(255))
    program: Mapped[str] = mapped_column(String(255))
    topics: Mapped[list['Topic']] = relationship(back_populates='course', order_by='Topic.number')


class Topic(Base):
    __tablename__ = 'topics'
    id: Mapped[int] = mapped_column(primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey('courses.id', ondelete='CASCADE'))
    number: Mapped[int] = mapped_column(SmallInteger)
    title: Mapped[str] = mapped_column(String(500))
    course: Mapped[Course] = relationship(back_populates='topics')


class Document(Base):
    __tablename__ = 'documents'
    id: Mapped[int] = mapped_column(primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey('courses.id', ondelete='CASCADE'))
    topic_id: Mapped[int | None] = mapped_column(ForeignKey('topics.id', ondelete='SET NULL'))
    title: Mapped[str] = mapped_column(String(500))
    file_type: Mapped[str] = mapped_column(String(16))
    file_path: Mapped[str] = mapped_column(String(1000))
    status: Mapped[DocStatus] = mapped_column(_enum(DocStatus), default=DocStatus.uploaded)
    error: Mapped[str | None] = mapped_column(Text)
    embed_model: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Chunk(Base):
    __tablename__ = 'chunks'
    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey('documents.id', ondelete='CASCADE'), index=True)
    topic_id: Mapped[int | None] = mapped_column(ForeignKey('topics.id', ondelete='SET NULL'))
    text: Mapped[str] = mapped_column(Text)
    section: Mapped[str | None] = mapped_column(String(500))
    page: Mapped[int | None] = mapped_column(Integer)
    embedding = mapped_column(Vector(EMBED_DIM))
    tsv = mapped_column(TSVECTOR, Computed("to_tsvector('russian', text)", persisted=True))
    __table_args__ = (
        Index('ix_chunks_embedding_hnsw', 'embedding', postgresql_using='hnsw',
              postgresql_ops={'embedding': 'vector_cosine_ops'}),
        Index('ix_chunks_tsv', 'tsv', postgresql_using='gin'),
    )


class Dialog(Base):
    __tablename__ = 'dialogs'
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), index=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Message(Base):
    __tablename__ = 'messages'
    id: Mapped[int] = mapped_column(primary_key=True)
    dialog_id: Mapped[int] = mapped_column(ForeignKey('dialogs.id', ondelete='CASCADE'), index=True)
    author: Mapped[Author] = mapped_column(_enum(Author))
    kind: Mapped[MessageKind] = mapped_column(_enum(MessageKind))
    text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    rating: Mapped[int | None] = mapped_column(SmallInteger)
    # сведения для мониторинга качества (миграция 0002): модель, версия промпта, время ответа
    model: Mapped[str | None] = mapped_column(String(255))
    prompt_version: Mapped[str | None] = mapped_column(String(32))
    ttft_ms: Mapped[int | None] = mapped_column(Integer)
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    __table_args__ = (CheckConstraint('rating in (-1, 1)', name='ck_messages_rating'),)


class AnswerSource(Base):
    __tablename__ = 'answer_sources'
    message_id: Mapped[int] = mapped_column(ForeignKey('messages.id', ondelete='CASCADE'), primary_key=True)
    chunk_id: Mapped[int] = mapped_column(ForeignKey('chunks.id', ondelete='CASCADE'), primary_key=True)
    rank: Mapped[int] = mapped_column(SmallInteger)
    similarity: Mapped[float] = mapped_column(Float)


class Task(Base):
    __tablename__ = 'tasks'
    id: Mapped[int] = mapped_column(primary_key=True)
    topic_id: Mapped[int] = mapped_column(ForeignKey('topics.id', ondelete='CASCADE'), index=True)
    kind: Mapped[TaskKind] = mapped_column(_enum(TaskKind))
    answer_type: Mapped[AnswerType] = mapped_column(_enum(AnswerType), default=AnswerType.single,
                                                    server_default=AnswerType.single.value)
    notation: Mapped[str | None] = mapped_column(String(64))
    set_title: Mapped[str | None] = mapped_column(String(255))
    section: Mapped[TaskSection] = mapped_column(_enum(TaskSection), default=TaskSection.topic,
                                                 server_default=TaskSection.topic.value)
    prompt: Mapped[str] = mapped_column(Text)
    # эталонный ответ преподавателя: по нему модель оценивает ответ студента в свободной форме
    reference_answer: Mapped[str | None] = mapped_column(Text)
    image: Mapped[str | None] = mapped_column(String(500))
    options: Mapped[list['Option']] = relationship(order_by='Option.id', cascade='all, delete-orphan')


class Option(Base):
    __tablename__ = 'options'
    id: Mapped[int] = mapped_column(primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey('tasks.id', ondelete='CASCADE'), index=True)
    text_or_area: Mapped[str] = mapped_column(Text)
    is_correct: Mapped[bool] = mapped_column(Boolean, default=False)
    explanation: Mapped[str] = mapped_column(Text, default='')


class Attempt(Base):
    __tablename__ = 'attempts'
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), index=True)
    task_id: Mapped[int] = mapped_column(ForeignKey('tasks.id', ondelete='CASCADE'), index=True)
    # выбранные варианты (один ответ, несколько ответов, «найди ошибку»); у ответа в свободной форме их нет
    options: Mapped[list['Option']] = relationship(secondary='attempt_options')
    # ответ студента в свободной форме и оценка близости к эталону (0…1), которую дала модель
    answer_text: Mapped[str | None] = mapped_column(Text)
    score: Mapped[float | None] = mapped_column(Float)
    # итог попытки: для вариантов – совпадение с правильным, для текста – score не ниже порога
    is_correct: Mapped[bool | None] = mapped_column(Boolean)
    feedback: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AttemptOption(Base):
    """Выбранный вариант ответа в попытке: при выборе нескольких вариантов – по строке на каждый."""
    __tablename__ = 'attempt_options'
    attempt_id: Mapped[int] = mapped_column(ForeignKey('attempts.id', ondelete='CASCADE'), primary_key=True)
    option_id: Mapped[int] = mapped_column(ForeignKey('options.id', ondelete='CASCADE'), primary_key=True, index=True)


class Achievement(Base):
    __tablename__ = 'achievements'
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(64), unique=True)
    title: Mapped[str] = mapped_column(String(255))
    condition: Mapped[str] = mapped_column(String(500))


class UserAchievement(Base):
    __tablename__ = 'user_achievements'
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), primary_key=True)
    achievement_id: Mapped[int] = mapped_column(ForeignKey('achievements.id', ondelete='CASCADE'), primary_key=True)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
