"""Начальное наполнение: курс, темы, достижения, банк заданий.

Тестовые вопросы хранятся в базе данных и редактируются преподавателем. Начальный банк из файла
seed_data/quizzes.json загружается один раз – при первом запуске, когда тестовых вопросов в базе еще нет.
Повторный запуск не дублирует курс и не перезаписывает изменения преподавателя.
"""
import json
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import (
    Achievement,
    AnswerType,
    Course,
    Option,
    Role,
    Task,
    TaskKind,
    TaskSection,
    Topic,
    User,
)
from .security import hash_password
from .seed_data import diagrams
from .services.progress import ACHIEVEMENTS

STATIC_DIR = Path(__file__).parent / 'seed_data' / 'static'
QUIZ_FILE = Path(__file__).parent / 'seed_data' / 'quizzes.json'


def load_quiz_bank(path: Path = QUIZ_FILE) -> list[dict]:
    return json.loads(path.read_text('utf-8'))

TOPICS = [
    'Основы проектирования информационных систем (жизненный цикл и сбор требований)',
    'Анализ, спецификация и управление требованиями к информационным системам. Применение функционального и '
    'структурного анализа',
    'Моделирование бизнес-процессов (BPMN) и данных (ER-модель, нормализация)',
    'Физическая модель данных и объектное моделирование в UML (варианты использования, классы и объекты)',
    'Поведенческое и структурное моделирование в UML, паттерны проектирования',
    'Проектирование архитектуры информационных систем (модель C4, архитектурные стили и распределенные архитектуры)',
    'Проектирование интерфейса и интеграции. Безопасность и качество информационных систем',
    'Данные и управление проектом по созданию информационных систем (инструменты, документирование и внедрение)',
]

FIND_ERROR = [
    (3, 'BPMN', 'Найдите ошибку на BPMN-диаграмме процесса обработки заявки.', 'bpmn_end_event.svg',
     diagrams.BPMN_ZONES),
    (4, 'UML', 'Найдите ошибку на диаграмме вариантов использования системы «Библиотека».', 'uml_actor_inside.svg',
     diagrams.UC_ZONES),
    (3, 'ER', 'Найдите ошибку во фрагменте логической модели данных.', 'er_many_to_many.svg', diagrams.ER_ZONES),
    (2, 'IDEF0', 'Найдите ошибку на диаграмме IDEF0.', 'idef0_control_bottom.svg', diagrams.IDEF0_ZONES),
    (2, 'DFD', 'Найдите ошибку на диаграмме потоков данных.', 'dfd_store_to_store.svg', diagrams.DFD_ZONES),
    (3, 'BPMN', 'Найдите ошибку на BPMN-диаграмме начала процесса.', 'bpmn_start_incoming.svg',
     diagrams.BPMN_START_ZONES),
    (4, 'UML', 'Найдите ошибку на диаграмме классов «Заказ – позиция».', 'uml_composition_end.svg',
     diagrams.UML_COMP_ZONES),
    (3, 'ER', 'Найдите ошибку в кардинальности связи «группа – студент».', 'er_cardinality.svg',
     diagrams.ER_CARD_ZONES),
    (2, 'IDEF0', 'Найдите ошибку на диаграмме IDEF0 «Сформировать отчет».', 'idef0_output_left.svg',
     diagrams.IDEF0_OUT_ZONES),
    (2, 'DFD', 'Найдите ошибку на диаграмме потоков данных поставки.', 'dfd_external_to_store.svg',
     diagrams.DFD_EXT_ZONES),
    (3, 'BPMN', 'Найдите ошибку на BPMN-диаграмме заказа с двумя участниками.', 'bpmn_pools.svg',
     diagrams.BPMN_POOL_ZONES),
    (4, 'UML', 'Найдите ошибку на диаграмме классов пользователей системы.', 'uml_generalization.svg',
     diagrams.UML_GEN_ZONES),
    (3, 'ER', 'Найдите ошибку на ER-диаграмме в нотации П. Чена.', 'er_chen_relationship.svg', diagrams.ER_CHEN_ZONES),
    (2, 'IDEF0', 'Найдите ошибку на диаграмме IDEF0 «Проверить документы».', 'idef0_mechanism_out.svg',
     diagrams.IDEF0_MECH_ZONES),
    (2, 'DFD', 'Найдите ошибку на диаграмме потоков данных расчета скидки.', 'dfd_black_hole.svg',
     diagrams.DFD_HOLE_ZONES),
    (2, 'IDEF3', 'Найдите ошибку на диаграмме IDEF3 обработки заказа.', 'idef3_junction_mismatch.svg',
     diagrams.IDEF3_JM_ZONES),
    (2, 'IDEF3', 'Найдите ошибку на диаграмме IDEF3 рассмотрения заявки.', 'idef3_junction_single.svg',
     diagrams.IDEF3_JS_ZONES),
    (2, 'IDEF3', 'Найдите ошибку на диаграмме IDEF3 процесса закупки.', 'idef3_duplicate_number.svg',
     diagrams.IDEF3_DN_ZONES),
    (3, 'IDEF1X', 'Найдите ошибку в модели IDEF1X «Заказ – строка заказа».', 'idef1x_dependent_entity.svg',
     diagrams.IDEF1X_DEP_ZONES),
    (3, 'IDEF1X', 'Найдите ошибку в модели IDEF1X «Отдел – сотрудник».', 'idef1x_missing_fk.svg',
     diagrams.IDEF1X_FK_ZONES),
    (3, 'IDEF1X', 'Найдите ошибку в модели IDEF1X «Клиент – заказ».', 'idef1x_relationship_line.svg',
     diagrams.IDEF1X_LINE_ZONES),
]


def _options(pairs):
    return [Option(text_or_area=text, is_correct=ok, explanation=expl) for text, ok, expl in pairs]


async def ensure_bank(session: AsyncSession, by_number: dict[int, int]) -> int:
    """Загружает начальный банк тестов в пустую базу и добавляет отсутствующие задания «Найди ошибку»."""
    added = 0
    quizzes = (await session.execute(select(func.count()).select_from(Task).where(Task.kind == TaskKind.quiz))
               ).scalar_one()
    if not quizzes:
        for item in load_quiz_bank():
            session.add(Task(topic_id=by_number[item['topic']], kind=TaskKind.quiz, notation=item['notation'],
                             answer_type=AnswerType(item.get('answer_type', 'single')),
                             reference_answer=item.get('reference_answer'),
                             section=TaskSection(item['section']), set_title=item['set_title'], prompt=item['prompt'],
                             options=_options((o['text'], o['correct'], o['explanation'])
                                              for o in item.get('options', []))))
            added += 1
    existing = {task.prompt: task for task in (await session.execute(
        select(Task).where(Task.kind == TaskKind.find_error))).scalars()}
    for topic, notation, prompt, image, zones in FIND_ERROR:
        task = existing.get(prompt)
        if task is None:
            session.add(Task(topic_id=by_number[topic], kind=TaskKind.find_error, notation=notation, prompt=prompt,
                             image=image, options=_options(zones)))
            added += 1
        elif task.image != image:
            task.image = image
    return added


async def seed(session: AsyncSession, teacher_login: str = '', teacher_password: str = '') -> bool:
    diagrams.write(STATIC_DIR)
    if teacher_login and teacher_password and not (await session.execute(
            select(User).where(User.login == teacher_login))).scalar_one_or_none():
        session.add(User(login=teacher_login, password_hash=hash_password(teacher_password), role=Role.teacher,
                         consent_at=datetime.now(UTC)))
        await session.commit()
    course = (await session.execute(select(Course).order_by(Course.id).limit(1))).scalar_one_or_none()
    created = course is None
    if created:
        course = Course(title='Проектирование информационных систем', program='09.03.03 Прикладная информатика')
        session.add(course)
        await session.flush()
        topics = [Topic(course_id=course.id, number=i, title=title) for i, title in enumerate(TOPICS, start=1)]
        session.add_all(topics)
        await session.flush()
        session.add_all([Achievement(code=c, title=t, condition=d) for c, t, d in ACHIEVEMENTS])
    else:
        topics = (await session.execute(select(Topic).where(Topic.course_id == course.id))).scalars().all()
    by_number = {topic.number: topic.id for topic in topics}
    added = await ensure_bank(session, by_number)
    await session.commit()
    return created or added > 0
