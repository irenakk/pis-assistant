"""Название набора заданий: несколько тестов по теме, зачет и экзамен"""
import sqlalchemy as sa

from alembic import op

revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('tasks', sa.Column('set_title', sa.String(length=255), nullable=True))


def downgrade() -> None:
    op.drop_column('tasks', 'set_title')
