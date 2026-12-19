"""Калибровка порога проверки ответов в свободной форме.

grading_cases.jsonl – размеченный набор ответов на открытые вопросы банка: для каждого вопроса верный
ответ своими словами (correct), неполный ответ без ключевого элемента эталона (partial) и неверный ответ
(wrong). Засчитываться должны только верные ответы. Каждый ответ оценивается моделью так же, как в
помощнике, а порог выбирается по наибольшей сбалансированной точности – серединой интервала лучших значений.
Для сравнения считается резервная лексическая оценка.

Запуск: python -m eval.grading_eval
"""
import argparse
import asyncio
import json
import math
from pathlib import Path

from app.config import get_settings
from app.llm.adapter import get_adapter
from app.rag.privacy import mask
from app.services.grading import SYSTEM, _parse_score, lexical_score

HERE = Path(__file__).parent
BANK = HERE.parent / 'app' / 'seed_data' / 'quizzes.json'


def load_cases() -> list[dict]:
    references = {item['prompt']: item['reference_answer'] for item in json.loads(BANK.read_text('utf-8'))
                  if item.get('answer_type') == 'text'}
    cases = [json.loads(line) for line in (HERE / 'grading_cases.jsonl').read_text('utf-8').splitlines() if line]
    for case in cases:
        case['reference'] = references[case['prompt']]
    return cases


async def model_score(case: dict) -> float | None:
    settings = get_settings()
    user = (f"Вопрос: {mask(case['prompt'])}\n\nЭталонный ответ: {mask(case['reference'])}\n\n"
            f"Ответ студента: {mask(case['answer'])}")
    data = await get_adapter().complete_json(
        [{'role': 'system', 'content': SYSTEM}, {'role': 'user', 'content': user}],
        model=settings.model_uri(settings.grading_model or settings.chat_model), max_tokens=300)
    return _parse_score(data)


def calibrate(scores: list[float], labels: list[bool]) -> dict:
    grid = [round(0.05 + i * 0.01, 2) for i in range(91)]  # 0,05 … 0,95
    pos = [s for s, ok in zip(scores, labels, strict=True) if ok]
    neg = [s for s, ok in zip(scores, labels, strict=True) if not ok]
    rows = []
    for t in grid:
        tpr = sum(s >= t for s in pos) / len(pos)
        tnr = sum(s < t for s in neg) / len(neg)
        rows.append({'t': t, 'accepted_correct': round(tpr, 3), 'rejected_incorrect': round(tnr, 3),
                     'balanced': round((tpr + tnr) / 2, 4)})
    best = max(r['balanced'] for r in rows)
    runs, cur = [], []
    for r in rows:
        if math.isclose(r['balanced'], best):
            cur.append(r['t'])
        elif cur:
            runs.append(cur)
            cur = []
    if cur:
        runs.append(cur)
    run = max(runs, key=len)
    return {'best_balanced': best, 'interval': [run[0], run[-1]], 'threshold': round((run[0] + run[-1]) / 2, 2),
            'grid': rows}


def at(scores: list[float], cases: list[dict], t: float) -> dict:
    out = {}
    for kind in ('correct', 'partial', 'wrong'):
        ks = [s for s, c in zip(scores, cases, strict=True) if c['kind'] == kind]
        out[kind] = {'n': len(ks), 'accepted': sum(s >= t for s in ks), 'mean_score': round(sum(ks) / len(ks), 3)}
    return out


async def run(out: Path) -> dict:
    cases = load_cases()
    scores = await asyncio.gather(*(model_score(c) for c in cases))
    failed = sum(s is None for s in scores)
    for c, s in zip(cases, scores, strict=True):
        c['model_score'] = s
        c['lexical_score'] = lexical_score(c['reference'], c['answer'])
    ok = [c for c in cases if c['model_score'] is not None]
    labels = [c['kind'] == 'correct' for c in ok]
    model = calibrate([c['model_score'] for c in ok], labels)
    lexical = calibrate([c['lexical_score'] for c in cases], [c['kind'] == 'correct' for c in cases])
    current = get_settings().answer_threshold
    summary = {
        'cases': len(cases), 'questions': len({c['prompt'] for c in cases}), 'model_failures': failed,
        'model': {k: v for k, v in model.items() if k != 'grid'},
        'model_at_threshold': at([c['model_score'] for c in ok], ok, model['threshold']),
        'model_at_current': {'threshold': current, **at([c['model_score'] for c in ok], ok, current)},
        'lexical': {k: v for k, v in lexical.items() if k != 'grid'},
        'lexical_at_threshold': at([c['lexical_score'] for c in cases], cases, lexical['threshold']),
    }
    out.mkdir(parents=True, exist_ok=True)
    (out / 'grading_eval.json').write_text(json.dumps(
        {'summary': summary, 'model_grid': model['grid'], 'lexical_grid': lexical['grid'], 'cases': cases},
        ensure_ascii=False, indent=1), 'utf-8')
    return summary


def main() -> None:
    p = argparse.ArgumentParser(prog='python -m eval.grading_eval', description=__doc__.split('\n')[0])
    p.add_argument('--out', default=str(HERE / 'results'), help='каталог для результатов')
    args = p.parse_args()
    print(json.dumps(asyncio.run(run(Path(args.out))), ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
