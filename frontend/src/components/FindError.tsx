import { useEffect, useState } from 'react';
import { api, stream } from '../api';
import type { AttemptResult, Course, NewAchievement, Source, Task, Zone } from '../types';
import AnswerText from './AnswerText';

// подсказки направляют внимание на правило нотации, не называя ошибочный элемент
const HINTS: Record<string, string> = {
  BPMN: 'Вспомните, какие потоки управления могут входить в события процесса и выходить из них.',
  UML: 'Проверьте, где должны располагаться акторы относительно границы системы.',
  ER: 'Вспомните, как в логической модели данных представляются связи «многие-ко-многим».',
  IDEF0: 'Проверьте, с какой стороны блока входят управления и механизмы.',
  DFD: 'Проверьте, между какими элементами диаграммы может проходить поток данных.',
};

export default function FindError({ course, onAchievements }: { course: Course; onAchievements: (a: NewAchievement[]) => void }) {
  const [tasks, setTasks] = useState<Task[]>([]);
  const [index, setIndex] = useState(0);
  const [shownId, setShownId] = useState<number | null>(null);
  const [review, setReview] = useState(false);
  const [chosen, setChosen] = useState<number | null>(null);
  const [result, setResult] = useState<AttemptResult | null>(null);
  const [hint, setHint] = useState(false);
  const [explanation, setExplanation] = useState<{ text: string; sources: Source[]; loading: boolean } | null>(null);

  useEffect(() => {
    api<Task[]>('/api/tasks?kind=find_error').then(setTasks).catch(() => undefined);
  }, []);

  const pending = tasks.filter((t) => !t.solved);
  const list = review ? tasks : pending;
  const pinned = shownId != null ? tasks.find((t) => t.id === shownId) : undefined;
  const task = result && pinned ? pinned : list[index];
  const solvedCount = tasks.filter((t) => t.solved).length;
  const zones = task?.options.map((o) => ({ id: o.id, zone: JSON.parse(o.text_or_area) as Zone })) ?? [];
  const topic = course.topics.find((t) => t.id === task?.topic_id);

  async function choose(optionId: number) {
    if (!task || result) return;
    setShownId(task.id);
    setChosen(optionId);
    const r = await api<AttemptResult>(`/api/tasks/${task.id}/attempt`, { body: { option_id: optionId } });
    setResult(r);
    if (r.correct) setTasks((list) => list.map((item) => (item.id === task.id ? { ...item, solved: true } : item)));
    onAchievements(r.achievements);
  }

  async function explain() {
    if (chosen === null) return;
    setExplanation({ text: '', sources: [], loading: true });
    await stream(`/api/tasks/${task.id}/explain`, { option_id: chosen }, ({ event, data }) => {
      if (event === 'token') setExplanation((e) => e && { ...e, text: e.text + data.t });
      if (event === 'done') setExplanation((e) => e && { ...e, sources: data.sources ?? [], loading: false });
    });
  }

  function resetAnswer() {
    setShownId(null);
    setChosen(null);
    setResult(null);
    setHint(false);
    setExplanation(null);
  }

  function next() {
    const correct = !!result?.correct;
    const pos = pending.findIndex((t) => t.id === task.id);
    resetAnswer();
    if (review) {
      setIndex((i) => (i + 1) % tasks.length);
      return;
    }
    if (correct) {
      setIndex((i) => (i >= pending.length ? 0 : i));
      return;
    }
    setIndex(pending.length ? (Math.max(pos, 0) + 1) % pending.length : 0);
  }

  if (!tasks.length) return <p className="muted pad">Загрузка заданий…</p>;
  if (!task) {
    return (
      <section className="page" aria-label="Задание «Найди ошибку»">
        <h1 className="page-title">Найди ошибку</h1>
        <div className="card result-card">
          <h2>Решено {solvedCount} из {tasks.length}</h2>
          <p className="muted">
            Прогресс сохранен. Решенные диаграммы больше не предлагаются, пока вы сами не откроете их для повторения.
          </p>
          <button className="btn primary" onClick={() => { setReview(true); setIndex(0); resetAnswer(); }}>
            Посмотреть решенные
          </button>
        </div>
      </section>
    );
  }
  return (
    <section className="page" aria-label="Задание «Найди ошибку»">
      <h1 className="page-title">
        Тема {topic?.number}. Нотация {task.notation} · решено {solvedCount} из {tasks.length}
      </h1>
      <span className="bar progress-line">
        <span style={{ width: `${(100 * solvedCount) / tasks.length}%` }} />
      </span>
      <div className="find-grid">
        <div className="card diagram-card">
          <p className="muted">{task.prompt}</p>
          <div className="diagram">
            <img src={task.image ?? ''} alt={`Диаграмма в нотации ${task.notation} с ошибкой`} draggable={false} />
            {zones.map(({ id, zone }) => {
              const state = !result ? '' : id === result.correct_option_id ? 'right' : id === chosen ? 'wrong' : 'off';
              return (
                <button
                  key={id}
                  className={`zone ${state}`}
                  style={{ left: `${zone.x * 100}%`, top: `${zone.y * 100}%`, width: `${zone.w * 100}%`, height: `${zone.h * 100}%` }}
                  aria-label={zone.label}
                  title={zone.label}
                  disabled={!!result}
                  onClick={() => void choose(id)}
                />
              );
            })}
          </div>
          <p className="muted small">Нажмите на элемент диаграммы, в котором допущена ошибка</p>
        </div>
        <aside className="card side-panel" aria-live="polite">
          {!result ? (
            <>
              <h2>Найдите элемент, нарушающий правила нотации</h2>
              {hint ? <p className="hint-box">{HINTS[task.notation ?? ''] ?? 'Сверьте элементы диаграммы с правилами нотации.'}</p> : null}
              <button className="btn" onClick={() => setHint(true)} disabled={hint}>
                Подсказка
              </button>
            </>
          ) : (
            <>
              <h2 className={result.correct ? 'ok-text' : 'bad-text'}>{result.correct ? 'Верно!' : 'Неверно'}</h2>
              <p>{result.explanation}</p>
              {explanation && (
                <div className="explain">
                  <h3>Пояснение</h3>
                  {explanation.text ? (
                    <AnswerText text={explanation.text} sources={explanation.sources.map((s) => ({ ...s, section: null, topic_id: null }))} />
                  ) : (
                    <p className="muted typing">Готовлю пояснение…</p>
                  )}
                  {explanation.sources.length > 0 && (
                    <p className="muted small">
                      Источники: {explanation.sources.map((s) => `[${s.n}] ${s.document}${s.page ? `, с. ${s.page}` : ''}`).join('; ')}
                    </p>
                  )}
                </div>
              )}
              <div className="row">
                <button className="btn" onClick={() => void explain()} disabled={!!explanation}>
                  Пояснить
                </button>
                <button className="btn" onClick={() => setHint(true)} disabled={hint}>
                  Подсказка
                </button>
              </div>
              {hint && <p className="hint-box">{HINTS[task.notation ?? '']}</p>}
              <button className="btn primary wide" onClick={next}>
                {result.correct ? 'Дальше' : 'Другое задание'}
              </button>
            </>
          )}
          <p className="muted small series">
            {review ? 'Повтор решенных заданий' : 'Нерешенные задания показываются, пока ответ не будет верным'}
          </p>
        </aside>
      </div>
    </section>
  );
}
