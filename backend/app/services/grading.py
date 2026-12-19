"""Проверка ответа в свободной форме: модель сравнивает его с эталоном преподавателя.

Оценка – смысловая близость от 0 до 1. Ответ считается верным, если близость не ниже порога
ANSWER_THRESHOLD. Если платформа модели недоступна, используется резервная лексическая близость
со своим порогом ANSWER_LEXICAL_THRESHOLD, чтобы студент не терял попытку из-за временного сбоя внешнего сервиса.
"""
import re
from difflib import SequenceMatcher

from ..config import get_settings
from ..llm.adapter import get_adapter
from ..rag.privacy import mask

SYSTEM = (
    'Ты проверяешь ответ студента по эталонному ответу преподавателя. '
    'Оцени смысловую близость ответа к эталону от 0 до 1: допускай синонимы, другую формулировку '
    'и перестановку частей, но не засчитывай пропуск ключевых понятий. '
    'Верни только JSON: {"score": <число от 0 до 1>, "feedback": "<краткий комментарий на русском>"}'
)

_WORD = re.compile(r'[a-zа-яё0-9]+', re.I)


def _stems(text: str) -> set[str]:
    return {w[:6] for w in _WORD.findall(text.lower().replace('ё', 'е')) if len(w) > 2}


def lexical_score(reference: str, answer: str) -> float:
    """Резервная оценка без модели: доля ключевых основ эталона, найденных в ответе."""
    ref, ans = _stems(reference), _stems(answer)
    if not ref:
        return 0.0
    overlap = len(ref & ans) / len(ref)
    # SequenceMatcher смягчает оценку для близких переформулировок
    ratio = SequenceMatcher(None, reference.lower(), answer.lower()).ratio()
    return round(min(1.0, 0.75 * overlap + 0.25 * ratio), 3)


def _parse_score(data: dict) -> float | None:
    for key in ('score', 'similarity', 'grade'):
        if key in data:
            try:
                value = float(data[key])
            except (TypeError, ValueError):
                continue
            if value > 1 and value <= 100:  # модель вернула проценты
                value /= 100
            return max(0.0, min(1.0, value))
    return None


async def grade_text_answer(question: str, reference: str, answer: str) -> tuple[float, str, bool]:
    """Возвращает (близость, комментарий, верно ли) для ответа студента."""
    settings = get_settings()
    threshold = settings.answer_threshold
    user = (f'Вопрос: {mask(question)}\n\n'
            f'Эталонный ответ: {mask(reference)}\n\n'
            f'Ответ студента: {mask(answer)}')
    score, feedback = None, ''
    try:
        model = settings.grading_model or settings.chat_model
        data = await get_adapter().complete_json(
            [{'role': 'system', 'content': SYSTEM}, {'role': 'user', 'content': user}],
            model=settings.model_uri(model), max_tokens=300)
        score = _parse_score(data)
        feedback = str(data.get('feedback') or '').strip()
    except Exception:  # платформа недоступна – не блокируем самопроверку
        score = None
    if score is None:
        threshold = settings.answer_lexical_threshold
        score = lexical_score(reference, answer)
        feedback = ('Ответ близок к эталону.' if score >= threshold
                    else 'Ответ не раскрывает ключевые элементы эталонного ответа.')
    return score, feedback, score >= threshold
