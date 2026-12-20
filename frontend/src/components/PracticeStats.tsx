import { useState } from 'react';
import type { PracticeStats as Practice } from '../types';

const KIND_LABEL: Record<Practice['by_type'][number]['kind'], string> = {
  single: 'Один вариант',
  multi: 'Несколько вариантов',
  text: 'Ответ своими словами',
  find_error: '«Найди ошибку»',
};

const percent = (value: number) => `${Math.round(value * 100)}%`;

function commonMistake(h: Practice['hardest'][number]): string {
  if (h.answer_type === 'text') return h.avg_score != null ? `средняя близость ${percent(h.avg_score)}` : '—';
  if (h.common_wrong) return `«${h.common_wrong}» · ${h.common_wrong_count}`;
  return h.answer_type === 'multi' ? 'отмечены не все верные варианты' : '—';
}

/** Блок статистики самопроверки в разделе «Статистика» рабочего места преподавателя. */
export default function PracticeStats({ practice }: { practice: Practice }) {
  const [allRejected, setAllRejected] = useState(false);
  return (
    <>
      <h2 className="block-title">Самопроверка по способам ответа</h2>
      <div className="topic-stats">
        <table className="table">
          <thead>
            <tr>
              <th>Способ ответа</th>
              <th className="num">Попыток</th>
              <th className="num">Верно</th>
              <th className="num">Доля верных</th>
              <th className="num">Средняя близость</th>
            </tr>
          </thead>
          <tbody>
            {practice.by_type.map((row) => (
              <tr key={row.kind}>
                <td>{KIND_LABEL[row.kind]}</td>
                <td className="num">{row.attempts}</td>
                <td className="num">{row.correct}</td>
                <td className="num">{row.attempts ? percent(row.correct / row.attempts) : '—'}</td>
                <td className="num">{row.kind === 'text' && row.avg_score != null ? percent(row.avg_score) : '—'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <h2 className="block-title">Трудные вопросы тестов</h2>
      <div className="topic-stats">
        <table className="table">
          <thead>
            <tr>
              <th>Вопрос</th>
              <th className="num">Попыток</th>
              <th className="num">Верно</th>
              <th>Частая ошибка</th>
            </tr>
          </thead>
          <tbody>
            {practice.hardest.map((h) => (
              <tr key={h.prompt}>
                <td>
                  <div>{h.prompt}</div>
                  <span className="muted small">{KIND_LABEL[h.answer_type]}</span>
                </td>
                <td className="num">{h.attempts}</td>
                <td className="num">{h.correct}</td>
                <td>{commonMistake(h)}</td>
              </tr>
            ))}
            {!practice.hardest.length && (
              <tr>
                <td colSpan={4} className="muted">
                  Ошибок в тестах пока нет
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      <h2 className="block-title">Не засчитанные ответы своими словами</h2>
      <div className="card">
        <p className="muted small">Если среди них есть верные ответы, уточните эталон вопроса.</p>
        <ul className="unanswered">
          {practice.rejected_text.slice(0, allRejected ? undefined : 5).map((r, i) => (
            <li key={i}>
              <span className="muted small">
                {new Date(r.date).toLocaleDateString('ru-RU')} · {r.question}
              </span>
              <span>
                {r.answer}{' '}
                {r.score != null && <span className="score-badge">близость {percent(r.score)}</span>}
              </span>
            </li>
          ))}
          {!practice.rejected_text.length && <li className="muted">Таких ответов нет</li>}
        </ul>
        {practice.rejected_text.length > 5 && (
          <button className="more" onClick={() => setAllRejected(!allRejected)}>
            {allRejected ? 'Свернуть' : `Показать все (${practice.rejected_text.length})`}
          </button>
        )}
      </div>
    </>
  );
}
