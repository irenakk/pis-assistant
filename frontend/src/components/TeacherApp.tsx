import { type FormEvent, useCallback, useEffect, useRef, useState } from 'react';
import { api, upload } from '../api';
import type { AnswerType, BankTask, Course, DocumentRow, Session, TaskDraft, TaskSection, TeacherStats } from '../types';
import Header, { useHashTab } from './Header';
import PracticeStats from './PracticeStats';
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
    <section className="teacher-home" aria-label="Статистика обращений и самопроверки">
      <h1 className="page-title">Статистика обращений и самопроверки</h1>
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
      {stats?.practice && <PracticeStats practice={stats.practice} />}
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
        <table className="table docs-table">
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
                <td className="doc-name">
                  {d.title} <span className="muted small">.{d.file_type}</span>
                </td>
                <td data-label="Тема">{d.topic ?? <span className="muted small">по фрагментам</span>}</td>
                <td data-label="Статус">
                  <span className={`status ${d.status}`} title={d.error ?? undefined}>
                    {STATUS[d.status]}
                  </span>
                </td>
                <td className="num" data-label="Фрагменты">
                  {d.status === 'indexed' ? d.chunks : '—'}
                </td>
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

type BankFilter = { section: TaskSection; topic: number };

const SECTION_LABEL: Record<TaskSection, string> = {
  topic: 'Тема курса',
  credit: 'Подготовка к зачету',
  exam: 'Вопросы к экзамену',
};

const TYPE_LABEL: Record<AnswerType, string> = {
  single: 'Один правильный ответ',
  multi: 'Несколько правильных ответов',
  text: 'Ответ вводит студент (проверяет модель)',
};

const EMPTY_OPTIONS = () =>
  [0, 1, 2, 3].map((i) => ({ text_or_area: '', is_correct: i === 0, explanation: '' }));

const EMPTY = (filter: BankFilter): TaskDraft => ({
  topic_number: filter.topic,
  kind: 'quiz',
  answer_type: 'single',
  section: filter.section,
  set_title: '',
  prompt: '',
  reference_answer: '',
  options: EMPTY_OPTIONS(),
});

function TaskBank({ course }: { course: Course | null }) {
  const [bank, setBank] = useState<BankTask[] | null>(null);
  const [filter, setFilter] = useState<BankFilter>({ section: 'topic', topic: 1 });
  const [editing, setEditing] = useState<number | 'new' | null>(null);
  const [draft, setDraft] = useState<TaskDraft>(EMPTY({ section: 'topic', topic: 1 }));
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);

  const load = useCallback(() => {
    api<BankTask[]>('/api/admin/tasks').then(setBank).catch(() => setBank([]));
  }, []);
  useEffect(load, [load]);

  const shown = (bank ?? []).filter((t) =>
    filter.section === 'topic' ? t.section === 'topic' && t.topic_number === filter.topic : t.section === filter.section,
  );
  const sets: { title: string; items: BankTask[] }[] = [];
  for (const t of shown) {
    const title = t.set_title || 'Без набора';
    const found = sets.find((x) => x.title === title);
    if (found) found.items.push(t);
    else sets.push({ title, items: [t] });
  }
  const setTitles = [...new Set((bank ?? []).filter((t) => t.section === draft.section).map((t) => t.set_title ?? ''))];

  function openNew() {
    setDraft(EMPTY(filter));
    setEditing('new');
    setMessage(null);
  }

  function openEdit(t: BankTask) {
    setDraft({
      topic_number: t.topic_number,
      kind: 'quiz',
      answer_type: t.answer_type,
      section: t.section,
      set_title: t.set_title ?? '',
      prompt: t.prompt,
      reference_answer: t.reference_answer ?? '',
      options: t.options.map((o) => ({ ...o })),
    });
    setEditing(t.id);
    setMessage(null);
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  async function suggest() {
    setBusy(true);
    setMessage(null);
    try {
      const query = `topic_number=${draft.topic_number}&answer_type=${draft.answer_type}`;
      const d = await api<TaskDraft>(`/api/admin/tasks/draft?${query}`, { body: {} });
      const text = draft.answer_type === 'text';
      setDraft({
        ...draft,
        prompt: d.prompt,
        reference_answer: text ? (d.reference_answer ?? '') : '',
        options: text ? [] : (d.options ?? []).map((o) => ({ explanation: '', is_correct: false, ...o })),
      });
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
      if (editing === 'new') await api('/api/admin/tasks', { body: draft });
      else await api(`/api/admin/tasks/${editing}`, { method: 'PUT', body: draft });
      setMessage({ ok: true, text: editing === 'new' ? 'Вопрос добавлен в банк заданий.' : 'Изменения сохранены.' });
      setEditing(null);
      load();
    } catch (err) {
      setMessage({ ok: false, text: (err as Error).message });
    }
  }

  async function remove(t: BankTask) {
    const warning = t.attempts ? ` Вместе с ним будут удалены попытки студентов (${t.attempts}).` : '';
    if (!window.confirm(`Удалить вопрос «${t.prompt}»?${warning}`)) return;
    await api(`/api/admin/tasks/${t.id}`, { method: 'DELETE' });
    if (editing === t.id) setEditing(null);
    load();
  }

  const setOption = (i: number, patch: Partial<TaskDraft['options'][number]>) =>
    setDraft((d) => ({
      ...d,
      options: d.options.map((o, j) =>
        j === i
          ? { ...o, ...patch }
          : d.answer_type === 'single' && patch.is_correct
            ? { ...o, is_correct: false }
            : o,
      ),
    }));

  function changeType(value: AnswerType) {
    setDraft((d) => ({
      ...d,
      answer_type: value,
      options: value === 'text' ? [] : d.options.length ? d.options : EMPTY_OPTIONS(),
      reference_answer: value === 'text' ? d.reference_answer : '',
    }));
  }

  function changeSection(value: TaskSection) {
    setDraft((d) => ({ ...d, section: value, set_title: '' }));
  }

  const removeOption = (i: number) =>
    setDraft((d) => {
      const options = d.options.filter((_, j) => j !== i);
      if (d.answer_type === 'single' && options.length && !options.some((o) => o.is_correct)) {
        options[0] = { ...options[0], is_correct: true };
      }
      return { ...d, options };
    });

  return (
    <section className="page bank-page" aria-label="Банк заданий">
      <div className="section-head">
        <h1 className="page-title">Банк заданий</h1>
        <button className="btn primary" onClick={openNew}>
          + Новый вопрос
        </button>
      </div>
      <div className="topic-chips" role="tablist" aria-label="Раздел банка заданий">
        {course?.topics.map((t) => (
          <button
            key={t.id}
            role="tab"
            className="chip"
            title={t.title}
            aria-selected={filter.section === 'topic' && filter.topic === t.number}
            onClick={() => setFilter({ section: 'topic', topic: t.number })}
          >
            Тема {t.number}
          </button>
        ))}
        {(['credit', 'exam'] as const).map((s) => (
          <button
            key={s}
            role="tab"
            className="chip chip-accent"
            aria-selected={filter.section === s}
            onClick={() => setFilter({ ...filter, section: s })}
          >
            {s === 'credit' ? 'Зачет' : 'Экзамен'}
          </button>
        ))}
      </div>
      {message && !editing && <p className={message.ok ? 'success' : 'error'}>{message.text}</p>}

      {editing !== null && (
        <form className="card form bank-editor" onSubmit={save}>
          <h2>{editing === 'new' ? 'Новый тестовый вопрос' : 'Изменение вопроса'}</h2>
          <div className="bank-fields">
            <label>
              Раздел
              <select value={draft.section} onChange={(e) => changeSection(e.target.value as TaskSection)}>
                {(Object.keys(SECTION_LABEL) as TaskSection[]).map((s) => (
                  <option key={s} value={s}>
                    {SECTION_LABEL[s]}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Тема
              <select value={draft.topic_number} onChange={(e) => setDraft({ ...draft, topic_number: Number(e.target.value) })}>
                {course?.topics.map((t) => (
                  <option key={t.id} value={t.number}>
                    {t.number}. {t.title}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Набор
              <input
                list="bank-sets"
                value={draft.set_title}
                onChange={(e) => setDraft({ ...draft, set_title: e.target.value })}
                placeholder="Название набора, например «Тест 3. Стандарты»"
              />
              <datalist id="bank-sets">
                {setTitles.map((t) => (
                  <option key={t} value={t} />
                ))}
              </datalist>
            </label>
          </div>
          <label>
            Вопрос
            <textarea value={draft.prompt} onChange={(e) => setDraft({ ...draft, prompt: e.target.value })} rows={2} required />
          </label>
          <label>
            Способ ответа
            <select value={draft.answer_type} onChange={(e) => changeType(e.target.value as AnswerType)}>
              {(Object.keys(TYPE_LABEL) as AnswerType[]).map((t) => (
                <option key={t} value={t}>
                  {TYPE_LABEL[t]}
                </option>
              ))}
            </select>
          </label>
          {draft.answer_type === 'text' ? (
            <label>
              Эталонный ответ преподавателя
              <textarea
                value={draft.reference_answer}
                onChange={(e) => setDraft({ ...draft, reference_answer: e.target.value })}
                rows={3}
                placeholder="Сформулируйте ответ, с которым модель будет сравнивать ответ студента по смыслу"
                required
              />
              <span className="hint">
                Модель оценит смысловую близость ответа студента к этому эталону и покажет процент совпадения.
              </span>
            </label>
          ) : (
            <fieldset className="options-edit">
              <legend>
                Варианты ответа ({draft.answer_type === 'multi' ? 'отметьте все правильные' : 'отметьте правильный'})
              </legend>
              {draft.options.map((o, i) => (
                <div key={o.id ?? `new-${i}`} className="option-edit with-remove">
                  <input
                    type={draft.answer_type === 'multi' ? 'checkbox' : 'radio'}
                    name="correct"
                    checked={!!o.is_correct}
                    onChange={(e) =>
                      setOption(i, { is_correct: draft.answer_type === 'multi' ? e.target.checked : true })
                    }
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
                  <button
                    type="button"
                    className="btn ghost small"
                    onClick={() => removeOption(i)}
                    disabled={draft.options.length <= 2}
                    aria-label={`Удалить вариант ${i + 1}`}
                  >
                    ✕
                  </button>
                </div>
              ))}
              {draft.options.length < 8 && (
                <button
                  type="button"
                  className="link add-option"
                  onClick={() =>
                    setDraft({
                      ...draft,
                      options: [...draft.options, { text_or_area: '', is_correct: false, explanation: '' }],
                    })
                  }
                >
                  + Добавить вариант
                </button>
              )}
            </fieldset>
          )}
          {message && <p className={message.ok ? 'success' : 'error'}>{message.text}</p>}
          <div className="row">
            <button className="btn primary">{editing === 'new' ? 'Добавить вопрос' : 'Сохранить изменения'}</button>
            {editing === 'new' && (
              <button type="button" className="btn" onClick={() => void suggest()} disabled={busy}>
                {busy ? 'Модель готовит черновик…' : 'Предложить черновик'}
              </button>
            )}
            <button type="button" className="btn ghost" onClick={() => setEditing(null)}>
              Отмена
            </button>
          </div>
        </form>
      )}

      {!bank ? (
        <p className="muted">Загрузка…</p>
      ) : !sets.length ? (
        <p className="muted">В этом разделе пока нет вопросов.</p>
      ) : (
        sets.map((s) => (
          <div key={s.title} className="bank-set">
            <h2 className="block-title">
              {s.title} <span className="muted small">· {s.items.length} вопр.</span>
            </h2>
            <ol className="bank-list">
              {s.items.map((t) => {
                const right = t.options.filter((o) => o.is_correct).map((o) => o.text_or_area);
                return (
                  <li key={t.id} className={`card bank-item${editing === t.id ? ' editing' : ''}`}>
                    <div className="bank-text">
                      <p className="bank-prompt">{t.prompt}</p>
                      <p className="muted small">
                        {TYPE_LABEL[t.answer_type]}
                        {t.answer_type === 'text' && t.reference_answer ? `: ${t.reference_answer}` : ''}
                        {t.answer_type !== 'text' && ` · верно: ${right.join('; ') || '—'}`}
                        {filter.section !== 'topic' && ` · тема ${t.topic_number}`}
                        {t.attempts > 0 && ` · попыток: ${t.attempts}`}
                      </p>
                    </div>
                    <div className="actions">
                      <button className="btn small" onClick={() => openEdit(t)}>
                        Изменить
                      </button>
                      <button className="btn small danger" onClick={() => void remove(t)}>
                        Удалить
                      </button>
                    </div>
                  </li>
                );
              })}
            </ol>
          </div>
        ))
      )}
    </section>
  );
}
