import { useEffect, useState } from 'react';
import { api } from '../api';
import { plural } from '../text';
import type { AttemptResult, Course, NewAchievement, Task, TaskSection } from '../types';

interface Props {
  course: Course;
  topicId: number | undefined;
  onTopic: (id: number) => void;
  onAchievements: (items: NewAchievement[]) => void;
}

/** Отдельные вкладки тестов помимо тем курса. */
export const EXTRA_SECTIONS: { id: Exclude<TaskSection, 'topic'>; label: string; caption: string }[] = [
  { id: 'credit', label: 'Зачет', caption: 'Подготовка к зачету: вопросы по темам 1–4' },
  { id: 'exam', label: 'Экзамен', caption: 'Вопросы к экзамену по курсу' },
];

const TYPE_LABEL: Record<Task['answer_type'], string> = {
  single: 'Один вариант',
  multi: 'Несколько вариантов',
  text: 'Ответ своими словами',
};

export default function Quiz({ course, topicId, onTopic, onAchievements }: Props) {
  const [section, setSection] = useState<TaskSection>('topic');
  const [tasks, setTasks] = useState<Task[] | null>(null);
  const [setTitle, setSetTitle] = useState<string | null>(null);
  const [index, setIndex] = useState(0);
  const [chosen, setChosen] = useState<number | null>(null);
  const [selected, setSelected] = useState<number[]>([]);
  const [answer, setAnswer] = useState('');
  const [result, setResult] = useState<AttemptResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [score, setScore] = useState(0);
  const topic = course.topics.find((t) => t.id === topicId);

  useEffect(() => {
    setSection('topic'); // переход к теме из диалога или боковой панели
  }, [topicId]);

  useEffect(() => {
    if (section === 'topic' && !topicId) return;
    setTasks(null);
    setSetTitle(null);
    setIndex(0);
    resetAnswer();
    setScore(0);
    const query = section === 'topic' ? `topic_id=${topicId}&section=topic` : `section=${section}`;
    api<Task[]>(`/api/tasks?kind=quiz&${query}`).then(setTasks).catch(() => setTasks([]));
  }, [topicId, section]);

  function resetAnswer() {
    setChosen(null);
    setSelected([]);
    setAnswer('');
    setResult(null);
  }

  const sets: { title: string; items: Task[] }[] = [];
  for (const task of tasks ?? []) {
    const title = task.set_title || 'Дополнительный тест';
    const found = sets.find((s) => s.title === title);
    if (found) found.items.push(task);
    else sets.push({ title, items: [task] });
  }
  const current = sets.find((s) => s.title === setTitle)?.items ?? [];

  function accept(task: Task, r: AttemptResult) {
    setResult(r);
    if (r.correct) {
      setScore((s) => s + 1);
      setTasks((list) => list?.map((item) => (item.id === task.id ? { ...item, solved: true } : item)) ?? null);
    }
    onAchievements(r.achievements);
  }

  async function choose(optionId: number) {
    const task = current[index];
    if (!task || result) return;
    setChosen(optionId);
    const r = await api<AttemptResult>(`/api/tasks/${task.id}/attempt`, { body: { option_id: optionId } });
    accept(task, r);
  }

  function toggle(optionId: number) {
    if (result) return;
    setSelected((ids) => (ids.includes(optionId) ? ids.filter((id) => id !== optionId) : [...ids, optionId]));
  }

  async function submitMulti() {
    const task = current[index];
    if (!task || result || !selected.length) return;
    setBusy(true);
    try {
      const r = await api<AttemptResult>(`/api/tasks/${task.id}/attempt-multi`, { body: { option_ids: selected } });
      accept(task, r);
    } finally {
      setBusy(false);
    }
  }

  async function submitText() {
    const task = current[index];
    if (!task || result || !answer.trim()) return;
    setBusy(true);
    try {
      const r = await api<AttemptResult>(`/api/tasks/${task.id}/attempt-text`, { body: { answer_text: answer.trim() } });
      accept(task, r);
    } finally {
      setBusy(false);
    }
  }

  function next() {
    setIndex((i) => i + 1);
    resetAnswer();
  }

  function openSet(title: string) {
    setSetTitle(title);
    setIndex(0);
    resetAnswer();
    setScore(0);
  }

  const task = current[index];
  const finished = setTitle !== null && current.length > 0 && index >= current.length;

  function optionState(id: number, task: Task): string {
    if (!result) return task.answer_type === 'multi' && selected.includes(id) ? 'selected' : '';
    if (task.answer_type === 'multi') {
      if (result.correct_option_ids?.includes(id)) return 'right';
      if (selected.includes(id)) return 'wrong';
      return 'dim';
    }
    if (id === result.correct_option_id) return 'right';
    return id === chosen ? 'wrong' : 'dim';
  }

  return (
    <section className="page" aria-label="Тесты по темам курса">
      <div className="page-head">
        <div>
          <p className="eyebrow">Самопроверка</p>
          <h1 className="page-title">Тесты по курсу</h1>
        </div>
      </div>
      <div className="topic-chips" role="tablist" aria-label="Тема">
        {course.topics.map((t) => (
          <button
            key={t.id}
            role="tab"
            aria-selected={section === 'topic' && t.id === topicId}
            className="chip"
            title={t.title}
            onClick={() => {
              setSection('topic');
              onTopic(t.id);
            }}
          >
            Тема {t.number}
          </button>
        ))}
        {EXTRA_SECTIONS.map((s) => (
          <button
            key={s.id}
            role="tab"
            aria-selected={section === s.id}
            className="chip chip-accent"
            title={s.caption}
            onClick={() => setSection(s.id)}
          >
            {s.label}
          </button>
        ))}
      </div>
      <p className="topic-caption">
        {section === 'topic' ? topic?.title : EXTRA_SECTIONS.find((s) => s.id === section)?.caption}
      </p>
      {!tasks ? (
        <p className="muted">Загрузка…</p>
      ) : !tasks.length ? (
        <p className="muted">В этом разделе пока нет тестовых вопросов.</p>
      ) : setTitle === null ? (
        <div className="test-list">
          {sets.map((s) => {
            const done = s.items.filter((t) => t.solved).length;
            return (
              <button key={s.title} className="card test-card" onClick={() => openSet(s.title)}>
                <span className="test-card-kicker">
                  {s.items.some((t) => t.answer_type === 'text') ? 'Есть развернутый ответ' : 'Тест'}
                </span>
                <span className="test-card-title">{s.title}</span>
                <span className="muted small">
                  {s.items.length} {plural(s.items.length, 'вопрос', 'вопроса', 'вопросов')} · решено {done} из{' '}
                  {s.items.length}
                </span>
                <span className="bar thin">
                  <span style={{ width: `${(100 * done) / s.items.length}%` }} />
                </span>
              </button>
            );
          })}
        </div>
      ) : finished ? (
        <div className="card result-card">
          <p className="eyebrow">Результат</p>
          <h2>
            {setTitle}: {score} из {current.length}
          </h2>
          <p className="muted">
            {score === current.length
              ? 'Все ответы верные.'
              : 'Перечитайте пояснения к ошибкам или задайте вопрос помощнику в диалоге.'}
          </p>
          <div className="row">
            <button className="btn primary" onClick={() => openSet(setTitle)}>
              Пройти тест еще раз
            </button>
            <button className="btn" onClick={() => setSetTitle(null)}>
              К списку тестов
            </button>
          </div>
        </div>
      ) : (
        task && (
          <div className="card quiz-card">
            <div className="quiz-meta">
              <span>
                {setTitle} · вопрос {index + 1} из {current.length}
              </span>
              <span className="type-tag">{TYPE_LABEL[task.answer_type]}</span>
              <span className="bar thin">
                <span style={{ width: `${(100 * index) / current.length}%` }} />
              </span>
            </div>
            <h2 className="quiz-prompt">{task.prompt}</h2>

            {task.answer_type === 'text' ? (
              <div className="text-answer">
                <textarea
                  value={answer}
                  onChange={(e) => setAnswer(e.target.value)}
                  rows={5}
                  maxLength={4000}
                  disabled={!!result || busy}
                  placeholder="Сформулируйте ответ своими словами…"
                  aria-label="Ответ на вопрос"
                />
                {!result && (
                  <button className="btn primary" onClick={() => void submitText()} disabled={busy || !answer.trim()}>
                    {busy ? 'Модель проверяет ответ…' : 'Проверить ответ'}
                  </button>
                )}
              </div>
            ) : (
              <div className="options">
                {task.options.map((o) => {
                  const state = optionState(o.id, task);
                  return (
                    <button
                      key={o.id}
                      className={`option ${state}${task.answer_type === 'multi' ? ' multi' : ''}`}
                      disabled={!!result}
                      aria-pressed={task.answer_type === 'multi' ? selected.includes(o.id) : undefined}
                      onClick={() => (task.answer_type === 'multi' ? toggle(o.id) : void choose(o.id))}
                    >
                      <span className="option-mark" aria-hidden="true">
                        {task.answer_type === 'multi' ? (selected.includes(o.id) ? '✓' : '') : ''}
                      </span>
                      {o.text_or_area}
                    </button>
                  );
                })}
              </div>
            )}
            {task.answer_type === 'multi' && !result && (
              <button className="btn primary" onClick={() => void submitMulti()} disabled={busy || !selected.length}>
                Проверить ответ
              </button>
            )}

            {result && (
              <div className={result.correct ? 'feedback ok' : 'feedback bad'} role="status">
                <strong>{result.correct ? 'Верно!' : 'Неверно.'}</strong>{' '}
                {result.score != null && (
                  <span className="score-badge" title="Оценка смысловой близости к эталону">
                    близость к эталону {Math.round(result.score * 100)}%
                  </span>
                )}{' '}
                {result.feedback ?? result.explanation}
                {result.reference_answer && (
                  <div className="reference">
                    <span className="reference-label">Эталонный ответ преподавателя</span>
                    {result.reference_answer}
                  </div>
                )}
              </div>
            )}
            {result && (
              <button className="btn primary" onClick={next}>
                {index + 1 < current.length ? 'Следующий вопрос →' : 'Завершить тест'}
              </button>
            )}
          </div>
        )
      )}
    </section>
  );
}
