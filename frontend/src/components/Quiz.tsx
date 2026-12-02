import { useEffect, useState } from 'react';
import { api } from '../api';
import type { AttemptResult, Course, NewAchievement, Task } from '../types';

interface Props {
  course: Course;
  topicId: number | undefined;
  onTopic: (id: number) => void;
  onAchievements: (items: NewAchievement[]) => void;
}

export default function Quiz({ course, topicId, onTopic, onAchievements }: Props) {
  const [tasks, setTasks] = useState<Task[] | null>(null);
  const [setTitle, setSetTitle] = useState<string | null>(null);
  const [index, setIndex] = useState(0);
  const [chosen, setChosen] = useState<number | null>(null);
  const [result, setResult] = useState<AttemptResult | null>(null);
  const [score, setScore] = useState(0);
  const topic = course.topics.find((t) => t.id === topicId);

  useEffect(() => {
    if (!topicId) return;
    setTasks(null);
    setSetTitle(null);
    setIndex(0);
    setChosen(null);
    setResult(null);
    setScore(0);
    api<Task[]>(`/api/tasks?topic_id=${topicId}&kind=quiz`).then(setTasks).catch(() => setTasks([]));
  }, [topicId]);

  const sets: { title: string; items: Task[] }[] = [];
  for (const task of tasks ?? []) {
    const title = task.set_title || 'Дополнительный тест';
    const found = sets.find((s) => s.title === title);
    if (found) found.items.push(task);
    else sets.push({ title, items: [task] });
  }
  const current = sets.find((s) => s.title === setTitle)?.items ?? [];

  async function choose(optionId: number) {
    const task = current[index];
    if (!task || result) return;
    setChosen(optionId);
    const r = await api<AttemptResult>(`/api/tasks/${task.id}/attempt`, { body: { option_id: optionId } });
    setResult(r);
    if (r.correct) {
      setScore((s) => s + 1);
      setTasks((list) => list?.map((item) => (item.id === task.id ? { ...item, solved: true } : item)) ?? null);
    }
    onAchievements(r.achievements);
  }

  function next() {
    setIndex((i) => i + 1);
    setChosen(null);
    setResult(null);
  }

  function openSet(title: string) {
    setSetTitle(title);
    setIndex(0);
    setChosen(null);
    setResult(null);
    setScore(0);
  }

  const task = current[index];
  const finished = setTitle !== null && current.length > 0 && index >= current.length;

  return (
    <section className="page" aria-label="Тесты по темам курса">
      <h1 className="page-title">Тесты для самопроверки</h1>
      <div className="topic-chips" role="tablist" aria-label="Тема">
        {course.topics.map((t) => (
          <button
            key={t.id}
            role="tab"
            aria-selected={t.id === topicId}
            className="chip"
            title={t.title}
            onClick={() => onTopic(t.id)}
          >
            Тема {t.number}
          </button>
        ))}
      </div>
      {topic && <p className="topic-caption">{topic.title}</p>}
      {!tasks ? (
        <p className="muted">Загрузка…</p>
      ) : !tasks.length ? (
        <p className="muted">По этой теме пока нет тестовых вопросов.</p>
      ) : setTitle === null ? (
        <div className="test-list">
          {sets.map((s) => {
            const done = s.items.filter((t) => t.solved).length;
            return (
              <button key={s.title} className="card test-card" onClick={() => openSet(s.title)}>
                <span className="test-card-title">{s.title}</span>
                <span className="muted small">
                  {s.items.length} вопросов · решено {done} из {s.items.length}
                </span>
              </button>
            );
          })}
        </div>
      ) : finished ? (
        <div className="card result-card">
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
              {setTitle} · вопрос {index + 1} из {current.length}
              <span className="bar thin">
                <span style={{ width: `${(100 * index) / current.length}%` }} />
              </span>
            </div>
            <h2 className="quiz-prompt">{task.prompt}</h2>
            <div className="options">
              {task.options.map((o) => {
                const state = !result
                  ? ''
                  : o.id === result.correct_option_id
                    ? 'right'
                    : o.id === chosen
                      ? 'wrong'
                      : 'dim';
                return (
                  <button key={o.id} className={`option ${state}`} disabled={!!result} onClick={() => void choose(o.id)}>
                    {o.text_or_area}
                  </button>
                );
              })}
            </div>
            {result && (
              <div className={result.correct ? 'feedback ok' : 'feedback bad'} role="status">
                <strong>{result.correct ? 'Верно!' : 'Неверно.'}</strong> {result.explanation}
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
