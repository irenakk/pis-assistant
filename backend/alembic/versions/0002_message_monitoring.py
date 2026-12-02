"""Сведения для мониторинга ответов: модель, версия промпта, время до первого фрагмента и полное время

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-12 04:05:00
"""
import sqlalchemy as sa

from alembic import op

revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('messages', sa.Column('model', sa.String(length=255), nullable=True))
    op.add_column('messages', sa.Column('prompt_version', sa.String(length=32), nullable=True))
    op.add_column('messages', sa.Column('ttft_ms', sa.Integer(), nullable=True))
    op.add_column('messages', sa.Column('duration_ms', sa.Integer(), nullable=True))
    op.create_index('ix_messages_created_at', 'messages', ['created_at'])


def downgrade() -> None:
    op.drop_index('ix_messages_created_at', table_name='messages')
    for column in ('duration_ms', 'ttft_ms', 'prompt_version', 'model'):
        op.drop_column('messages', column)
