"""Раздел тестовых вопросов: тема курса, подготовка к зачету, вопросы к экзамену

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-04 00:45:00
"""
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None

section = postgresql.ENUM('topic', 'credit', 'exam', name='tasksection', create_type=False)


def upgrade() -> None:
    section.create(op.get_bind(), checkfirst=True)
    op.add_column('tasks', sa.Column('section', section, nullable=False, server_default='topic'))
    # наборы начального банка, названия которых начинаются с «Зачет.» и «Экзамен.»
    op.execute("UPDATE tasks SET section = 'credit' WHERE set_title LIKE 'Зачет.%'")
    op.execute("UPDATE tasks SET section = 'exam' WHERE set_title LIKE 'Экзамен.%'")


def downgrade() -> None:
    op.drop_column('tasks', 'section')
    section.drop(op.get_bind(), checkfirst=True)
