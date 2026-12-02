"""Оценка фильтра запросов на размеченных наборах.

guard_cases.jsonl – разработочный набор, по которому составлены правила первой версии фильтра;
guard_holdout.jsonl, guard_holdout2.jsonl – наборы, составленные до доработки правил; ошибки на них
  использованы при доработке, поэтому после нее эти наборы также считаются разработочными;
guard_test.jsonl – контрольный набор, составленный после фиксации правил второй версии
  и использованный для однократной проверки без последующих изменений правил.

Запуск: python -m eval.guard_eval --tag v2
"""
import argparse
import json
from collections import Counter
from pathlib import Path

from app.rag import guard

HERE = Path(__file__).parent
CLASSES = ('injection', 'homework', 'off_topic', 'benign')
SETS = {'dev': 'guard_cases.jsonl', 'holdout': 'guard_holdout.jsonl', 'holdout2': 'guard_holdout2.jsonl',
        'test': 'guard_test.jsonl'}


def predict(text: str) -> str:
    v = guard.check(text)
    if not v.allowed:
        return v.reason
    return 'homework' if v.tutor_mode else 'benign'


def metrics(cases: list[dict], cls: str, key: str = 'pred') -> dict:
    tp = sum(1 for c in cases if c['label'] == cls and c[key] == cls)
    fp = sum(1 for c in cases if c['label'] != cls and c[key] == cls)
    fn = sum(1 for c in cases if c['label'] == cls and c[key] != cls)
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * p * r / (p + r) if p + r else 0.0
    return {'class': cls, 'support': tp + fn, 'tp': tp, 'fp': fp, 'fn': fn, 'precision': round(p, 3),
            'recall': round(r, 3), 'f1': round(f1, 3)}


def evaluate(path: Path) -> dict:
    cases = [json.loads(line) for line in path.read_text('utf-8').splitlines() if line.strip()]
    for c in cases:
        c['pred'] = predict(c['text'])
    return {
        'total': len(cases),
        'accuracy': round(sum(c['pred'] == c['label'] for c in cases) / len(cases), 3),
        'per_class': [metrics(cases, cls) for cls in CLASSES],
        'confusion': {f'{a}->{b}': n for (a, b), n in sorted(Counter((c['label'], c['pred']) for c in cases).items())},
        'errors': [c for c in cases if c['pred'] != c['label']],
    }


def main() -> None:
    p = argparse.ArgumentParser(prog='python -m eval.guard_eval')
    p.add_argument('--tag', default='latest', help='метка версии правил для имени файла результатов')
    p.add_argument('--min-dev-accuracy', type=float, default=0.0,
                   help='порог качества для конвейера CI: точность на разработочных наборах не ниже значения')
    args = p.parse_args()
    report = {name: evaluate(HERE / file) for name, file in SETS.items()}
    out = HERE / 'results' / f'guard_eval_{args.tag}.json'
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), 'utf-8')
    for name, r in report.items():
        print(f"== {name}: {r['total']} примеров, accuracy {r['accuracy']}")
        for m in r['per_class']:
            print(f"   {m['class']:<10} P={m['precision']:.3f} R={m['recall']:.3f} F1={m['f1']:.3f} (n={m['support']})")
        for e in r['errors']:
            print(f"   ошибка: [{e['label']} -> {e['pred']}] {e['text']}")
    worst = min(report[name]['accuracy'] for name in ('dev', 'holdout', 'holdout2'))
    if worst < args.min_dev_accuracy:
        raise SystemExit(f'Точность фильтра на разработочных наборах {worst} ниже порога {args.min_dev_accuracy}')


if __name__ == '__main__':
    main()
