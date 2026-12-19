"""Зачет и экзамен: все вопросы переведены на ответ в свободной форме по эталону"""
import sqlalchemy as sa

from alembic import op

revision = '0006'
down_revision = '0005'
branch_labels = None
depends_on = None

PROMPT_FIX = {
    'Отметьте стадии жизненного цикла автоматизированной системы по ГОСТ 34.':
        'Перечислите стадии жизненного цикла автоматизированной системы по ГОСТ 34.',
}


def _reference(answer_type: str, options: list[tuple[str, str]]) -> str:
    """Собирает эталонный ответ из правильных вариантов и пояснений преподавателя."""
    if answer_type == 'single':
        text, explanation = options[0]
        explanation = (explanation or '').strip()
        return f'{text.strip()}. {explanation}'.strip() if explanation else text.strip()
    parts = [text.strip().rstrip('.') for text, _ in options]
    return '; '.join(parts) + '.'


def upgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text(
        "SELECT id, prompt, answer_type FROM tasks "
        "WHERE kind = 'quiz' AND section IN ('credit', 'exam') ORDER BY id")).all()
    for task_id, prompt, answer_type in rows:
        if answer_type == 'text':
            continue
        options = bind.execute(sa.text(
            'SELECT text_or_area, explanation FROM options '
            'WHERE task_id = :task_id AND is_correct IS TRUE ORDER BY id'), {'task_id': task_id}).all()
        if not options:
            continue
        reference = _reference(answer_type, [(text, explanation) for text, explanation in options])
        new_prompt = PROMPT_FIX.get(prompt, prompt)
        # сохраняем историю попыток: отвязываем их от удаляемых вариантов
        bind.execute(sa.text('UPDATE attempts SET option_id = NULL WHERE task_id = :task_id'), {'task_id': task_id})
        bind.execute(sa.text(
            'UPDATE tasks SET answer_type = CAST(:answer_type AS answertype), '
            'reference_answer = :reference_answer, prompt = :prompt WHERE id = :task_id'),
            {'answer_type': 'text', 'reference_answer': reference, 'prompt': new_prompt, 'task_id': task_id})
        bind.execute(sa.text('DELETE FROM options WHERE task_id = :task_id'), {'task_id': task_id})


def downgrade() -> None:
    # обратное преобразование текстовых ответов в варианты невозможно без исходного банка
    pass
