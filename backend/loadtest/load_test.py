"""Нагрузочный тест API помощника с имитатором языковой модели.

Тест проверяет серверную часть – аутентификацию, фильтр запросов, гибридный поиск, сохранение
истории и потоковую передачу ответа – при одновременной работе нескольких студентов. Задержки
модели задаются параметрами имитатора (время до первого токена и интервал между токенами), поэтому
результаты характеризуют сервер и ограничение числа одновременных генераций, а не платформу модели.

Запуск (база данных с проиндексированными материалами уже подготовлена):
    python -m loadtest.load_test --concurrency 2 10 --users 1 5 10 20 --questions 5
"""
import argparse
import asyncio
import json
import os
import random
import subprocess
import sys
import time
from pathlib import Path

import httpx

HERE = Path(__file__).parent
GOLDEN = HERE.parent / 'eval' / 'golden.jsonl'


def percentile(values: list[float], p: float) -> float | None:
    if not values:
        return None
    xs = sorted(values)
    pos = (len(xs) - 1) * p / 100
    lo, hi = int(pos), min(int(pos) + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (pos - lo)


async def student(client: httpx.AsyncClient, n: int, questions: list[str], count: int, think: float,
                  out: list[dict]) -> None:
    """Один студент: регистрация, затем count вопросов, каждый в новом диалоге."""
    login = f'load_{os.getpid()}_{n}_{random.randrange(10**9)}'
    r = await client.post('/api/auth/register', json={'login': login, 'password': 'load-test-1', 'consent': True})
    headers = {'Authorization': f"Bearer {r.json()['token']}"}
    for q in random.sample(questions, count):
        started, ttft, kind, error = time.monotonic(), None, None, None
        try:
            dialog = (await client.post('/api/chat/dialogs', headers=headers)).json()['id']
            async with client.stream('POST', f'/api/chat/dialogs/{dialog}/ask', headers=headers,
                                     json={'question': q}) as resp:
                resp.raise_for_status()
                event = None
                async for line in resp.aiter_lines():
                    if line.startswith('event: '):
                        event = line[7:]
                    elif line.startswith('data: ') and event == 'token' and ttft is None:
                        ttft = time.monotonic() - started
                    elif line.startswith('data: ') and event == 'done':
                        kind = json.loads(line[6:])['kind']
                    elif line.startswith('data: ') and event == 'error':
                        error = json.loads(line[6:])['detail']
        except Exception as e:  # обрыв соединения, ошибка сервера
            error = str(e)[:200]
        out.append({'ttft': ttft, 'total': time.monotonic() - started, 'kind': kind, 'error': error})
        await asyncio.sleep(think)


async def scenario(base: str, users: int, count: int, think: float, questions: list[str]) -> dict:
    results: list[dict] = []
    limits = httpx.Limits(max_connections=users * 2 + 10)
    async with httpx.AsyncClient(base_url=base, timeout=300, limits=limits) as client:
        started = time.monotonic()
        await asyncio.gather(*(student(client, i, questions, count, think, results) for i in range(users)))
        wall = time.monotonic() - started
    ok = [r for r in results if not r['error'] and r['ttft'] is not None]
    ttft, total = [r['ttft'] for r in ok], [r['total'] for r in ok]
    errors = {}
    for r in results:
        if r not in ok:
            key = r['error'] or f"нет фрагментов ответа (kind={r['kind']})"
            errors[key] = errors.get(key, 0) + 1
    return {'users': users, 'requests': len(results), 'errors': len(results) - len(ok), 'error_details': errors,
            'answers': sum(1 for r in ok if r['kind'] == 'answer'),
            'ttft_p50': percentile(ttft, 50), 'ttft_p95': percentile(ttft, 95),
            'total_p50': percentile(total, 50), 'total_p95': percentile(total, 95),
            'throughput_per_min': len(ok) / wall * 60, 'wall_seconds': wall}


def start_server(port: int, concurrency: int, delay_first: float, delay_token: float, words: int) -> subprocess.Popen:
    env = {**os.environ, 'LLM_PROVIDER': 'fake', 'MAX_CONCURRENT_GENERATIONS': str(concurrency),
           'FAKE_DELAY_FIRST': str(delay_first), 'FAKE_DELAY_TOKEN': str(delay_token), 'FAKE_ANSWER_WORDS': str(words),
           'MIN_SIMILARITY': '0'}  # каждый вопрос проходит полный путь до генерации ответа
    proc = subprocess.Popen([sys.executable, '-m', 'uvicorn', 'app.main:app', '--port', str(port), '--log-level',
                             'warning'], env=env, cwd=HERE.parent, stdout=subprocess.DEVNULL,
                            stderr=(HERE / 'results' / f'server_{concurrency}.log').open('w'))
    for _ in range(100):
        try:
            if httpx.get(f'http://127.0.0.1:{port}/api/health', timeout=1).status_code == 200:
                return proc
        except httpx.HTTPError:
            pass
        time.sleep(0.2)
    proc.kill()
    raise SystemExit('сервер не запустился')


def plot(rows: list[dict], out: Path) -> None:
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 11, 'axes.spines.top': False,
                         'axes.spines.right': False, 'axes.grid': True, 'grid.color': '#e4e3df', 'axes.axisbelow': True})
    colors = ['#2a78d6', '#eb6834', '#1baf7a']
    fig, ax = plt.subplots(figsize=(8, 4.2))
    for color, c in zip(colors, sorted({r['concurrency'] for r in rows}), strict=False):
        rs = [r for r in rows if r['concurrency'] == c]
        xs = [r['users'] for r in rs]
        ax.plot(xs, [r['ttft_p95'] for r in rs], color=color, lw=2, marker='o',
                label=f'95-й процентиль, генераций одновременно: {c}')
        ax.plot(xs, [r['ttft_p50'] for r in rs], color=color, lw=2, ls=':', marker='o', label=f'медиана, {c}')
    ax.axhline(5, color='#52514e', lw=1, ls='--')
    ax.text(rows[0]['users'], 5.15, 'НФТ-3: 5 с', color='#52514e')
    ax.set_xlabel('Число одновременно работающих студентов')
    ax.set_ylabel('Время до первого фрагмента ответа, с')
    ax.legend(frameon=False, fontsize=9)
    fig.tight_layout()
    fig.savefig(out / 'load_test.png', dpi=200)
    plt.close(fig)


def main() -> None:
    p = argparse.ArgumentParser(prog='python -m loadtest.load_test')
    p.add_argument('--concurrency', type=int, nargs='+', default=[2, 10],
                   help='значения MAX_CONCURRENT_GENERATIONS (квота платформы)')
    p.add_argument('--users', type=int, nargs='+', default=[1, 5, 10, 20])
    p.add_argument('--questions', type=int, default=5, help='вопросов на одного студента')
    p.add_argument('--think', type=float, default=1.0, help='пауза между вопросами студента, с')
    p.add_argument('--delay-first', type=float, default=0.8, help='имитатор: время до первого токена, с')
    p.add_argument('--delay-token', type=float, default=0.03, help='имитатор: интервал между словами ответа, с')
    p.add_argument('--answer-words', type=int, default=150, help='имитатор: длина ответа в словах')
    p.add_argument('--port', type=int, default=8099)
    p.add_argument('--out', default=str(HERE / 'results'))
    args = p.parse_args()
    random.seed(42)
    questions = [json.loads(line)['question'] for line in GOLDEN.read_text('utf-8').splitlines()
                 if line.strip() and json.loads(line)['kind'] == 'in_scope']
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for c in args.concurrency:
        proc = start_server(args.port, c, args.delay_first, args.delay_token, args.answer_words)
        try:
            for u in args.users:
                r = asyncio.run(scenario(f'http://127.0.0.1:{args.port}', u, args.questions, args.think, questions))
                r['concurrency'] = c
                rows.append(r)
                print(f"генераций {c}, студентов {u:>2}: запросов {r['requests']}, ошибок {r['errors']}, "
                      f"первый фрагмент p50 {r['ttft_p50']:.2f} с / p95 {r['ttft_p95']:.2f} с, "
                      f"полное время p50 {r['total_p50']:.2f} с, {r['throughput_per_min']:.1f} ответов/мин")
                for message, count in r['error_details'].items():
                    print(f'   ошибка ({count}): {message}')
        finally:
            proc.terminate()
            proc.wait(10)
    meta = {k: getattr(args, k) for k in ('questions', 'think', 'delay_first', 'delay_token', 'answer_words')}
    (out / 'load_test.json').write_text(json.dumps({'params': meta, 'rows': rows}, ensure_ascii=False, indent=2),
                                        'utf-8')
    plot(rows, out)


if __name__ == '__main__':
    main()
