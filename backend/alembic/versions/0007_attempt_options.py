"""Выбранные варианты попытки: отдельная таблица attempt_options вместо столбца attempts.option_id

При выборе нескольких вариантов попытка ссылается на несколько строк options, поэтому выбор хранится
в ассоциативной таблице: по строке на каждый выбранный вариант. Ранее выбранные варианты переносятся.
"""
import sqlalchemy as sa

from alembic import op

revision = '0007'
down_revision = '0006'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('attempt_options',
    sa.Column('attempt_id', sa.Integer(), nullable=False),
    sa.Column('option_id', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['attempt_id'], ['attempts.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['option_id'], ['options.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('attempt_id', 'option_id')
    )
    op.create_index(op.f('ix_attempt_options_option_id'), 'attempt_options', ['option_id'], unique=False)
    op.execute('INSERT INTO attempt_options (attempt_id, option_id) '
               'SELECT id, option_id FROM attempts WHERE option_id IS NOT NULL')
    op.drop_column('attempts', 'option_id')


def downgrade() -> None:
    op.add_column('attempts', sa.Column('option_id', sa.Integer(), nullable=True))
    op.create_foreign_key('attempts_option_id_fkey', 'attempts', 'options', ['option_id'], ['id'], ondelete='CASCADE')
    # в одном столбце помещается только один вариант: для попыток с несколькими вариантами берется первый
    op.execute('UPDATE attempts a SET option_id = s.option_id FROM '
               '(SELECT attempt_id, min(option_id) AS option_id FROM attempt_options GROUP BY attempt_id) s '
               'WHERE s.attempt_id = a.id')
    op.drop_index(op.f('ix_attempt_options_option_id'), table_name='attempt_options')
    op.drop_table('attempt_options')
