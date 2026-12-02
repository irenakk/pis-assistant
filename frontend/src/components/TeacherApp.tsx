import { type FormEvent, useCallback, useEffect, useRef, useState } from 'react';
import { api, upload } from '../api';
import type { Course, DocumentRow, Session, TaskDraft, TeacherStats } from '../types';
import Header, { useHashTab } from './Header';
import WeeklyChart from './WeeklyChart';

const TABS = ['stats', 'materials', 'tasks'] as const;
type Tab = (typeof TABS)[number];

const STATUS: Record<DocumentRow['status'], string> = {
  uploaded: 'В очереди',
  indexing: 'Индексируется',
  indexed: 'Проиндексирован',
  error: 'Ошибка',
};

export default function TeacherApp({ session, onSignOut }: { session: Session; onSignOut: () => void }) {
  const [tab, setTab] = useHashTab<Tab>(TABS, 'stats');
  const [course, setCourse] = useState<Course | null>(null);
  useEffect(() => {
    api<Course>('/api/course').then(setCourse).catch(() => undefined);
  }, []);
  return (
    <div className="app">
      <Header
        title="Помощник по курсу «ПИС» · преподаватель"
        login={session.login}
        tabs={[
          { id: 'stats', label: 'Статистика' },
          { id: 'materials', label: 'Индексация' },
          { id: 'tasks', label: 'Банк заданий' },
        ]}
        active={tab}
        onTab={setTab}
        onSignOut={onSignOut}
      />
      <main className="content wide">
        {tab === 'stats' ? <StatsPage /> : tab === 'materials' ? <MaterialsPage course={course} /> : <TaskBank course={course} />}
      </main>
    </div>
  );
}

function StatsPage() {
  const [stats, setStats] = useState<TeacherStats | null>(null);
  const [allUnanswered, setAllUnanswered] = useState(false);

  useEffect(() => {
    api<TeacherStats>('/api/admin/stats').then(setStats).catch(() => undefined);
  }, []);

  const maxTopic = Math.max(1, ...(stats?.topics.map((t) => t.questions) ?? [1]));
  return (
    <section className="teacher-home" aria-label="Статистика обращений">
      <h1 className="page-title">Статистика обращений</h1>
      <div className="kpis">
        <div className="kpi">
          <div className="kpi-value">{stats?.students ?? '—'}</div>
          <div className="kpi-label">Студентов с вопросами</div>
        </div>
        <div className="kpi">
          <div className="kpi-value">{stats?.questions ?? '—'}</div>
          <div className="kpi-label">Вопросов</div>
        </div>
        <div className="kpi">
          <div className="kpi-value">{stats?.answers ?? '—'}</div>
          <div className="kpi-label">Ответов по материалам</div>
        </div>
        <div className="kpi">
          <div className="kpi-value">{stats?.no_answer ?? '—'}</div>
          <div className="kpi-label">Без ответа</div>
        </div>
        <div className="kpi">
          <div className="kpi-value">{stats?.refusals ?? '—'}</div>
          <div className="kpi-label">Отклонено фильтром</div>
        </div>
        <div className="kpi">
          <div className="kpi-value">{stats?.helpful_share != null ? `${Math.round(stats.helpful_share * 100)}%` : '—'}</div>
          <div className="kpi-label">Полезных ответов</div>
        </div>
      </div>
      <h2 className="block-title">Число вопросов по дням</h2>
      <div className="card">{stats && <WeeklyChart data={stats.per_day} label="Число вопросов по дням" />}</div>
      <h2 className="block-title">Число вопросов по неделям</h2>
      <div className="card">{stats && <WeeklyChart data={stats.per_week} label="Число вопросов по неделям" />}</div>
      <h2 className="block-title">Темы: вопросы и практика</h2>
      <div className="topic-stats">
        <table className="table">
          <thead>
            <tr>
              <th>Тема</th>
              <th className="num">Вопросы</th>
              <th className="num">Тесты</th>
              <th className="num">Верно</th>
              <th className="num">Найди ошибку</th>
              <th className="num">Верно</th>
            </tr>
          </thead>
          <tbody>
            {[...(stats?.topics ?? [])].sort((a, b) => a.number - b.number).map((t) => (
              <tr key={t.number}>
                <td>
                  <span className="muted small">Тема {t.number}</span>
                  <div>{t.title}</div>
                  <span className="bar thin" title={`${t.questions} вопросов`}>
                    <span style={{ width: `${(100 * t.questions) / maxTopic}%` }} />
                  </span>
                </td>
                <td className="num">{t.questions}</td>
                <td className="num">{t.quiz}</td>
                <td className="num">{t.quiz ? `${t.quiz_correct}` : '—'}</td>
                <td className="num">{t.find_error}</td>
                <td className="num">{t.find_error ? `${t.find_error_correct}` : '—'}</td>
              </tr>
            ))}
            {stats && !stats.topics.length && (
              <tr>
                <td colSpan={6} className="muted">Тем курса пока нет</td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      <h2 className="block-title">Вопросы без ответа</h2>
      <div className="card">
        <ul className="unanswered">
          {stats?.unanswered.slice(0, allUnanswered ? undefined : 6).map((u, i) => (
            <li key={i}>
              <span className="muted small">{new Date(u.date).toLocaleDateString('ru-RU')}</span>
              {u.question}
            </li>
          ))}
          {stats && !stats.unanswered.length && <li className="muted">Таких вопросов нет</li>}
        </ul>
        {stats && stats.unanswered.length > 6 && (
          <button className="more" onClick={() => setAllUnanswered(!allUnanswered)}>
            {allUnanswered ? 'Свернуть' : `Показать все (${stats.unanswered.length})`}
          </button>
        )}
      </div>
    </section>
  );
}

function MaterialsPage({ course }: { course: Course | null }) {
  const [docs, setDocs] = useState<DocumentRow[]>([]);
  const [topic, setTopic] = useState('');
  const [message, setMessage] = useState('');
  const fileRef = useRef<HTMLInputElement>(null);

  const load = useCallback(() => {
    api<DocumentRow[]>('/api/admin/documents').then(setDocs).catch(() => undefined);
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  // пока документы индексируются, таблица обновляется каждые 3 с
  useEffect(() => {
    if (!docs.some((d) => d.status === 'uploaded' || d.status === 'indexing')) return;
    const timer = window.setTimeout(load, 3000);
    return () => window.clearTimeout(timer);
  }, [docs, load]);

  async function onFile(files: FileList | null) {
    if (!files?.length) return;
    setMessage('');
    for (const file of Array.from(files)) {
      const form = new FormData();
      form.append('file', file);
      form.append('title', file.name.replace(/\.[^.]+$/, ''));
      if (topic) form.append('topic_number', topic);
      try {
        await upload('/api/admin/documents', form);
      } catch (e) {
        setMessage(`${file.name}: ${(e as Error).message}`);
      }
    }
    if (fileRef.current) fileRef.current.value = '';
    load();
  }

  async function action(id: number, kind: 'reindex' | 'delete') {
    if (kind === 'delete' && !window.confirm('Удалить материал и его фрагменты из базы знаний?')) return;
    if (kind === 'delete') await api(`/api/admin/documents/${id}`, { method: 'DELETE' });
    else await api(`/api/admin/documents/${id}/reindex`, { body: {} });
    load();
  }

  return (
    <section aria-label="Индексация материалов">
        <div className="section-head">
          <h1 className="page-title">Индексация материалов</h1>
          <div className="row">
            <select value={topic} onChange={(e) => setTopic(e.target.value)} aria-label="Тема загружаемого материала">
              <option value="">Тема – автоматически</option>
              {course?.topics.map((t) => (
                <option key={t.id} value={t.number}>
                  Тема {t.number}
                </option>
              ))}
            </select>
            <label className="btn primary">
              + Загрузить материал
              <input
                ref={fileRef}
                type="file"
                accept=".pdf,.docx,.html,.htm,.txt,.md"
                multiple
                hidden
                onChange={(e) => void onFile(e.target.files)}
              />
            </label>
          </div>
        </div>
        {message && <p className="error">{message}</p>}
        <table className="table">
          <thead>
            <tr>
              <th>Документ</th>
              <th>Тема</th>
              <th>Статус</th>
              <th className="num">Фрагменты</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {docs.map((d) => (
              <tr key={d.id}>
                <td>
                  {d.title} <span className="muted small">.{d.file_type}</span>
                </td>
                <td className="nowrap">{d.topic ?? <span className="muted small">по фрагментам</span>}</td>
                <td>
                  <span className={`status ${d.status}`} title={d.error ?? undefined}>
                    {STATUS[d.status]}
                  </span>
                </td>
                <td className="num">{d.status === 'indexed' ? d.chunks : '—'}</td>
                <td className="actions">
                  <button className="btn small" onClick={() => void action(d.id, 'reindex')}>
                    Переиндексировать
                  </button>
                  <button className="btn small danger" onClick={() => void action(d.id, 'delete')}>
                    Удалить
                  </button>
                </td>
              </tr>
            ))}
            {!docs.length && (
              <tr>
                <td colSpan={5} className="muted">
                  Материалы еще не загружены. Поддерживаются PDF, DOCX, HTML, TXT и Markdown.
                </td>
              </tr>
            )}
          </tbody>
        </table>
    </section>
  );
}

const EMPTY = (): TaskDraft => ({
  topic_number: 1,
  kind: 'quiz',
  prompt: '',
  options: [0, 1, 2, 3].map((i) => ({ text_or_area: '', is_correct: i === 0, explanation: '' })),
});

function TaskBank({ course }: { course: Course | null }) {
  const [draft, setDraft] = useState<TaskDraft>(EMPTY);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);

  async function suggest() {
    setBusy(true);
    setMessage(null);
    try {
      const d = await api<TaskDraft>(`/api/admin/tasks/draft?topic_number=${draft.topic_number}`, { body: {} });
      setDraft({ ...d, options: d.options.map((o) => ({ explanation: '', is_correct: false, ...o })) });
      setMessage({ ok: true, text: 'Черновик предложен моделью по материалам темы. Проверьте его перед сохранением.' });
    } catch (e) {
      setMessage({ ok: false, text: (e as Error).message });
    } finally {
      setBusy(false);
    }
  }

  async function save(e: FormEvent) {
    e.preventDefault();
    try {
      await api('/api/admin/tasks', { body: draft });
      setDraft({ ...EMPTY(), topic_number: draft.topic_number });
      setMessage({ ok: true, text: 'Вопрос добавлен в банк заданий.' });
    } catch (err) {
      setMessage({ ok: false, text: (err as Error).message });
    }
  }

  const setOption = (i: number, patch: Partial<TaskDraft['options'][number]>) =>
    setDraft((d) => ({
      ...d,
      options: d.options.map((o, j) =>
        j === i ? { ...o, ...patch } : patch.is_correct ? { ...o, is_correct: false } : o,
      ),
    }));

  return (
    <section className="page narrow">
      <h1 className="page-title">Новый тестовый вопрос</h1>
      <form className="card form" onSubmit={save}>
        <div className="row align-end">
          <label className="grow">
            Тема
            <select value={draft.topic_number} onChange={(e) => setDraft({ ...draft, topic_number: Number(e.target.value) })}>
              {course?.topics.map((t) => (
                <option key={t.id} value={t.number}>
                  {t.number}. {t.title}
                </option>
              ))}
            </select>
          </label>
          <button type="button" className="btn primary" onClick={() => void suggest()} disabled={busy}>
            {busy ? 'Модель готовит черновик…' : 'Предложить черновик'}
          </button>
        </div>
        <label>
          Вопрос
          <textarea value={draft.prompt} onChange={(e) => setDraft({ ...draft, prompt: e.target.value })} rows={2} required />
        </label>
        <fieldset className="options-edit">
          <legend>Варианты ответа (отметьте правильный)</legend>
          {draft.options.map((o, i) => (
            <div key={i} className="option-edit">
              <input
                type="radio"
                name="correct"
                checked={!!o.is_correct}
                onChange={() => setOption(i, { is_correct: true })}
                aria-label={`Вариант ${i + 1} правильный`}
              />
              <input
                value={o.text_or_area}
                onChange={(e) => setOption(i, { text_or_area: e.target.value })}
                placeholder={`Вариант ${i + 1}`}
                required
              />
              <input
                value={o.explanation ?? ''}
                onChange={(e) => setOption(i, { explanation: e.target.value })}
                placeholder="Пояснение к варианту"
              />
            </div>
          ))}
        </fieldset>
        {message && <p className={message.ok ? 'success' : 'error'}>{message.text}</p>}
        <button className="btn primary">Сохранить вопрос</button>
      </form>
    </section>
  );
}
