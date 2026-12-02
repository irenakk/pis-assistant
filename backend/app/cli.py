"""Служебные команды: python -m app.cli <команда>."""
import argparse
import asyncio
import json
import shutil
import time
import uuid
from pathlib import Path

from sqlalchemy import func, select

from . import db
from .config import get_settings
from .indexing.extract import EXTRACTORS
from .indexing.worker import process_next
from .models import Course, DocStatus, Document
from .seed import seed


async def load_corpus(folder: Path, index_now: bool) -> None:
    s = get_settings()
    files_dir = Path(s.files_dir)
    files_dir.mkdir(parents=True, exist_ok=True)
    async with db.sessionmaker()() as session:
        await seed(session)
        course_id = (await session.execute(select(Course.id).order_by(Course.id).limit(1))).scalar_one()
        existing = set((await session.execute(select(Document.title))).scalars())
        for f in sorted(folder.iterdir()):
            if f.suffix.lower() not in EXTRACTORS or f.stem in existing:
                continue
            target = files_dir / f'{uuid.uuid4().hex}{f.suffix.lower()}'
            shutil.copy(f, target)
            session.add(Document(course_id=course_id, title=f.stem, file_type=f.suffix.lower().lstrip('.'),
                                 file_path=str(target), status=DocStatus.uploaded))
            print('добавлен документ:', f.name)
        await session.commit()
    if index_now:
        while await process_next():
            pass
    await wait_indexed()


async def wait_indexed(timeout: int = 1800) -> None:
    for _ in range(timeout // 3):
        async with db.sessionmaker()() as session:
            rows = dict((await session.execute(select(Document.status, func.count()).group_by(Document.status))).all())
        pending = rows.get(DocStatus.uploaded, 0) + rows.get(DocStatus.indexing, 0)
        if not pending:
            print('индексация завершена:', {k.value: v for k, v in rows.items()})
            return
        await asyncio.sleep(3)
    raise SystemExit('индексация не завершилась за отведенное время')


# варианты параметров запроса, при которых модели семейства Qwen3.6 могут отвечать без рассуждений
REASONING_CANDIDATES = [
    ('параметры по умолчанию', '', ''),
    ('chat_template_kwargs.enable_thinking = false', '', '{"chat_template_kwargs": {"enable_thinking": false}}'),
    ('enable_thinking = false', '', '{"enable_thinking": false}'),
    ('reasoning_effort = low', 'low', ''),
]


async def check_llm() -> None:
    """Проверяет доступ к платформе и подбирает параметры, при которых основная модель отвечает без рассуждений."""
    from .llm.adapter import YandexAdapter, parse_json
    base = get_settings()
    if base.llm_provider != 'yandex':
        raise SystemExit('Проверка выполняется только для LLM_PROVIDER=yandex')
    if not base.yandex_api_key or not base.yandex_folder_id:
        raise SystemExit('Не заданы YANDEX_API_KEY и YANDEX_FOLDER_ID в файле .env')
    adapter = YandexAdapter(base)
    for kind in ('doc', 'query'):
        vec = (await adapter.embed(['Каскадная модель жизненного цикла'], kind=kind))[0]
        print(f'Эмбеддинги ({kind}): размерность {len(vec)} – OK')
    judge = base.model_uri(base.judge_model)
    verdict = parse_json(await adapter.complete(
        [{'role': 'user', 'content': 'Верни только JSON {"ok": true}'}], model=judge))
    print(f'Модель-судья {judge}: {verdict} – OK')

    messages = [{'role': 'system', 'content': 'Отвечай кратко, по-русски.'},
                {'role': 'user', 'content': 'Что такое каскадная модель жизненного цикла? Ответь одним предложением.'}]
    print(f'\nОсновная модель {adapter.chat_model}:')
    results = []
    for label, effort, extra in REASONING_CANDIDATES:
        a = YandexAdapter(base.model_copy(update={'chat_reasoning_effort': effort, 'chat_extra_body': extra}))
        started = time.monotonic()
        try:
            text = ''.join([t async for t in a.stream_chat(messages, model=a.chat_model)]).strip()
            g = a.last_generation
            results.append({'label': label, 'effort': effort, 'extra': extra, 'ttft': g['ttft'],
                            'reasoning': g['reasoning_chars'], 'total': time.monotonic() - started, 'text': text})
            print(f'  {label}: первый фрагмент через {g["ttft"]:.2f} с, рассуждения {g["reasoning_chars"]} симв., '
                  f'ответ: {text[:70]}')
        except Exception as e:  # параметр не поддерживается платформой
            print(f'  {label}: ошибка – {str(e)[:150]}')
    ok = [r for r in results if r['ttft'] is not None]
    if not ok:
        raise SystemExit('Основная модель недоступна: проверьте ключ API, идентификатор каталога '
                         'и роль ai.languageModels.user у сервисного аккаунта')
    best = min([r for r in ok if r['reasoning'] == 0] or ok, key=lambda r: r['ttft'])
    usage_ok = False
    try:  # поддерживает ли платформа передачу числа токенов в потоковом ответе
        a = YandexAdapter(base.model_copy(update={'chat_reasoning_effort': best['effort'],
                                                  'chat_extra_body': best['extra'], 'llm_stream_usage': True}))
        ''.join([t async for t in a.stream_chat(messages, model=a.chat_model)])
        usage_ok = bool(a.last_generation.get('usage'))
        print(f"\nЧисло токенов в потоковом ответе: {a.last_generation.get('usage') or 'не передается'}")
    except Exception as e:
        print(f'\nЧисло токенов в потоковом ответе: параметр не поддерживается ({str(e)[:100]})')
    print(f'\nРекомендуется: {best["label"]}. Строки для файла .env:')
    print(f'CHAT_REASONING_EFFORT={best["effort"]}')
    print(f"CHAT_EXTRA_BODY='{best['extra']}'" if best['extra'] else 'CHAT_EXTRA_BODY=')
    print(f'LLM_STREAM_USAGE={"true" if usage_ok else "false"}')
    out = Path('eval/results')
    out.mkdir(parents=True, exist_ok=True)
    (out / 'check_llm.json').write_text(json.dumps(results, ensure_ascii=False, indent=2), 'utf-8')


async def report(days: int) -> None:
    """Сводка показателей эксплуатации по неделям, моделям и версиям промпта."""
    from .services.stats import quality_report
    async with db.sessionmaker()() as session:
        rows = await quality_report(session, days)
    if not rows:
        print('За период ответов не было')
    for r in rows:
        print(f"{r['week']}  {r['model'] or '—'}  промпт {r['prompt_version'] or '—'}: ответов {r['answers']}, "
              f"«нет ответа» {r['no_answer_share']}, отказов {r['refusals']}, полезных {r['helpful_share']}, "
              f"первый фрагмент p50/p95 {r['ttft_p50_ms']}/{r['ttft_p95_ms']} мс")


def main() -> None:
    p = argparse.ArgumentParser(prog='python -m app.cli')
    sub = p.add_subparsers(dest='cmd', required=True)
    sub.add_parser('seed')
    lc = sub.add_parser('load-corpus')
    lc.add_argument('folder', type=Path)
    lc.add_argument('--index-now', action='store_true', help='индексировать в этом процессе, без обработчика')
    sub.add_parser('wait-indexed')
    sub.add_parser('check-llm', help='проверить доступ к платформе и подобрать режим без рассуждений')
    rp = sub.add_parser('report', help='показатели эксплуатации по неделям, моделям и версиям промпта')
    rp.add_argument('--days', type=int, default=30)
    a = p.parse_args()

    async def run():
        try:
            if a.cmd == 'seed':
                s = get_settings()
                async with db.sessionmaker()() as session:
                    print('данные добавлены' if await seed(session, s.teacher_login, s.teacher_password)
                          else 'данные уже есть')
            elif a.cmd == 'load-corpus':
                await load_corpus(a.folder, a.index_now)
            elif a.cmd == 'wait-indexed':
                await wait_indexed()
            elif a.cmd == 'check-llm':
                await check_llm()
            elif a.cmd == 'report':
                await report(a.days)
        finally:
            await db.dispose()

    asyncio.run(run())


if __name__ == '__main__':
    main()
