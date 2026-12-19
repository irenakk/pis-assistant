"""Способы ответа на тесты: несколько правильных вариантов и ответ в свободной форме

Добавляет тип ответа к заданию и эталонный ответ преподавателя, а также сохраняет попытки
по заданию в целом (task_id) с оценкой модели для текстовых ответов. На существующую базу
добавляет новые вопросы из банка seed_data/quizzes.json, у которых способ ответа не single.
"""
import json
from pathlib import Path

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None

answer_type = postgresql.ENUM('single', 'multi', 'text', name='answertype', create_type=False)

QUIZ_FILE = Path(__file__).resolve().parents[2] / 'app' / 'seed_data' / 'quizzes.json'


def _insert_new_questions() -> None:
    """Наполняет существующую базу новыми вопросами; на пустой базе начальный банк загрузит seed."""
    bind = op.get_bind()
    topics = {number: topic_id for topic_id, number in bind.execute(
        sa.text('SELECT id, number FROM topics ORDER BY number')).all()}
    if not topics:
        return  # база еще не создана: курс и темы появятся при первом запуске приложения
    items = json.loads(QUIZ_FILE.read_text('utf-8'))
    for item in items:
        if item.get('answer_type', 'single') == 'single':
            continue
        topic_id = topics.get(item['topic'])
        if topic_id is None:
            continue
        exists = bind.execute(
            sa.text('SELECT 1 FROM tasks WHERE topic_id = :topic_id AND prompt = :prompt'),
            {'topic_id': topic_id, 'prompt': item['prompt']}).first()
        if exists:
            continue
        task_id = bind.execute(sa.text(
            'INSERT INTO tasks (topic_id, kind, answer_type, notation, set_title, section, prompt, reference_answer) '
            'VALUES (:topic_id, CAST(:kind AS taskkind), CAST(:answer_type AS answertype), :notation, :set_title, '
            'CAST(:section AS tasksection), :prompt, :reference_answer) RETURNING id'), {
            'topic_id': topic_id, 'kind': 'quiz', 'answer_type': item.get('answer_type', 'single'),
            'notation': item.get('notation'), 'set_title': item.get('set_title'),
            'section': item['section'], 'prompt': item['prompt'],
            'reference_answer': item.get('reference_answer')}).scalar_one()
        for option in item.get('options', []):
            bind.execute(sa.text(
                'INSERT INTO options (task_id, text_or_area, is_correct, explanation) '
                'VALUES (:task_id, :text, :correct, :explanation)'), {
                'task_id': task_id, 'text': option['text'], 'correct': option['correct'],
                'explanation': option.get('explanation', '')})


def upgrade() -> None:
    answer_type.create(op.get_bind(), checkfirst=True)
    op.add_column('tasks', sa.Column('answer_type', answer_type, nullable=False, server_default='single'))
    op.add_column('tasks', sa.Column('reference_answer', sa.Text(), nullable=True))

    op.add_column('attempts', sa.Column('task_id', sa.Integer(), nullable=True))
    op.add_column('attempts', sa.Column('answer_text', sa.Text(), nullable=True))
    op.add_column('attempts', sa.Column('score', sa.Float(), nullable=True))
    op.add_column('attempts', sa.Column('is_correct', sa.Boolean(), nullable=True))
    op.add_column('attempts', sa.Column('feedback', sa.Text(), nullable=True))
    # существующие попытки получают задание и итог из выбранного варианта
    op.execute('UPDATE attempts a SET task_id = o.task_id, is_correct = o.is_correct '
               'FROM options o WHERE o.id = a.option_id')
    op.alter_column('attempts', 'task_id', existing_type=sa.Integer(), nullable=False)
    op.alter_column('attempts', 'option_id', existing_type=sa.Integer(), nullable=True)
    op.create_foreign_key('fk_attempts_task_id', 'attempts', 'tasks', ['task_id'], ['id'], ondelete='CASCADE')
    op.create_index(op.f('ix_attempts_task_id'), 'attempts', ['task_id'], unique=False)
    op.create_check_constraint('ck_attempts_score', 'attempts', 'score IS NULL OR (score >= 0 AND score <= 1)')

    _insert_new_questions()


def downgrade() -> None:
    op.execute("DELETE FROM tasks WHERE answer_type <> 'single'")
    op.drop_constraint('ck_attempts_score', 'attempts', type_='check')
    op.drop_index(op.f('ix_attempts_task_id'), table_name='attempts')
    op.drop_constraint('fk_attempts_task_id', 'attempts', type_='foreignkey')
    op.execute('DELETE FROM attempts WHERE option_id IS NULL')
    op.alter_column('attempts', 'option_id', existing_type=sa.Integer(), nullable=False)
    for column in ('feedback', 'is_correct', 'score', 'answer_text', 'task_id'):
        op.drop_column('attempts', column)
    op.drop_column('tasks', 'reference_answer')
    op.drop_column('tasks', 'answer_type')
    answer_type.drop(op.get_bind(), checkfirst=True)
