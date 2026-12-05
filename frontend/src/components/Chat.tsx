import { type FormEvent, type KeyboardEvent, type ReactNode, useEffect, useRef, useState } from 'react';
import { api, stream } from '../api';
import type { ChatMessage, Course, DialogSummary, NewAchievement } from '../types';
import AnswerText from './AnswerText';

const EXAMPLES = [
  'Чем каскадная модель жизненного цикла отличается от спиральной?',
  'Из каких этапов состоит интервью со стейкхолдером?',
  'Какие формы текущего контроля предусмотрены по дисциплине?',
  'Как выявлять скрытые требования?',
];

interface Props {
  course: Course;
  side: ReactNode;
  onAchievements: (items: NewAchievement[]) => void;
  onCheckTopic: (topicId: number) => void;
}

export default function Chat({ course, side, onAchievements, onCheckTopic }: Props) {
  const [dialogs, setDialogs] = useState<DialogSummary[]>([]);
  const [dialogId, setDialogId] = useState<number | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [question, setQuestion] = useState('');
  const [busy, setBusy] = useState(false);
  const [menu, setMenu] = useState(false);
  const endRef = useRef<HTMLDivElement>(null);

  async function openDialog(id: number) {
    setMenu(false);
    setDialogId(id);
    setMessages(await api<ChatMessage[]>(`/api/chat/dialogs/${id}/messages`));
  }

  function startNew() {
    setMenu(false);
    setDialogId(null);
    setMessages([]);
  }

  useEffect(() => {
    if (!menu) return;
    const onKey = (e: globalThis.KeyboardEvent) => {
      if (e.key === 'Escape') setMenu(false);
    };
    document.addEventListener('keydown', onKey);
    const prev = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => {
      document.removeEventListener('keydown', onKey);
      document.body.style.overflow = prev;
    };
  }, [menu]);

  // при открытии раздела восстанавливается последний диалог и список прошлых
  useEffect(() => {
    api<DialogSummary[]>('/api/chat/dialogs')
      .then(async (rows) => {
        setDialogs(rows);
        if (!rows.length) return;
        setDialogId(rows[0].id);
        setMessages(await api<ChatMessage[]>(`/api/chat/dialogs/${rows[0].id}/messages`));
      })
      .catch(() => undefined);
  }, []);

  useEffect(() => {
    endRef.current?.scrollIntoView({ block: 'end' });
  }, [messages]);

  const updateLast = (fn: (m: ChatMessage) => ChatMessage) =>
    setMessages((ms) => [...ms.slice(0, -1), fn(ms[ms.length - 1])]);

  async function send(text: string) {
    const q = text.trim();
    if (!q || busy) return;
    setBusy(true);
    setQuestion('');
    try {
      let id = dialogId;
      if (id === null) {
        id = (await api<{ id: number }>('/api/chat/dialogs', { body: {} })).id;
        setDialogId(id);
      }
      setMessages((ms) => [
        ...ms,
        { author: 'student', kind: 'question', text: q, sources: [] },
        { author: 'assistant', kind: 'answer', text: '', sources: [], streaming: true },
      ]);
      let achievements: NewAchievement[] = [];
      await stream(`/api/chat/dialogs/${id}/ask`, { question: q }, ({ event, data }) => {
        if (event === 'meta') updateLast((m) => ({ ...m, kind: data.kind, sources: data.sources, tutorMode: data.tutor_mode }));
        else if (event === 'token') updateLast((m) => ({ ...m, text: m.text + data.t }));
        else if (event === 'error') updateLast((m) => ({ ...m, error: data.detail }));
        else if (event === 'done') updateLast((m) => ({ ...m, id: data.message_id, kind: data.kind, streaming: false }));
        else if (event === 'achievements') achievements = data.new;
      });
      onAchievements(achievements);
      setDialogs(await api<DialogSummary[]>('/api/chat/dialogs'));
    } catch (e) {
      updateLast((m) => ({ ...m, streaming: false, error: (e as Error).message }));
    } finally {
      setBusy(false);
    }
  }

  async function rate(index: number, value: 1 | -1) {
    const m = messages[index];
    if (!m.id) return;
    const next = m.rating === value ? 0 : value;
    await api(`/api/chat/messages/${m.id}/rating`, { body: { value: next } });
    setMessages((ms) => ms.map((x, i) => (i === index ? { ...x, rating: next || null } : x)));
  }

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    void send(question);
  }

  function onKey(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      void send(question);
    }
  }

  const topicNumber = (topicId: number | null) => course.topics.find((t) => t.id === topicId)?.number;
  const newDisabled = busy || (dialogId === null && !messages.length);

  const dialogList = () => (
    <aside className="dialog-rail" aria-label="Прошлые диалоги">
      <p className="dialog-rail-title">Прошлые диалоги</p>
      {!dialogs.length && <p className="muted small">Пока нет сохраненных диалогов.</p>}
      {dialogs.map((d) => (
        <button
          key={d.id}
          className="dialog-item"
          aria-current={d.id === dialogId}
          disabled={busy}
          onClick={() => void openDialog(d.id)}
        >
          <span className="dialog-preview">{d.preview || 'Пустой диалог'}</span>
          <span className="muted small">
            {new Date(d.started_at).toLocaleString('ru-RU', {
              day: 'numeric',
              month: 'short',
              hour: '2-digit',
              minute: '2-digit',
            })}
          </span>
        </button>
      ))}
    </aside>
  );

  return (
    <section className="chat" aria-label="Диалог с помощником">
      <div className="chat-toolbar">
        <button
          type="button"
          className="nav-toggle"
          aria-expanded={menu}
          aria-controls="study-menu"
          onClick={() => setMenu(true)}
        >
          <span className="burger" aria-hidden="true">
            <span />
            <span />
            <span />
          </span>
          Меню
        </button>
        <h1 className="page-title">Диалог с помощником</h1>
      </div>
      {menu && (
        <button type="button" className="nav-scrim" aria-label="Закрыть меню" onClick={() => setMenu(false)} />
      )}
      <div id="study-menu" className="mobile-drawer" hidden={!menu}>
        <div className="drawer-head">
          <strong>Меню</strong>
          <button type="button" className="btn small" onClick={() => setMenu(false)}>
            Закрыть
          </button>
        </div>
        <button type="button" className="btn wide" onClick={startNew} disabled={newDisabled}>
          Новый диалог
        </button>
        <div onClick={(e) => (e.target as HTMLElement).closest('.topic') && setMenu(false)}>{side}</div>
        {dialogList()}
      </div>
      <div className="chat-body">
        <div className="desktop-rail">
          <button type="button" className="btn ghost new-dialog" onClick={startNew} disabled={newDisabled}>
            Новый диалог
          </button>
          {dialogList()}
        </div>
      <div className="messages">
        {!messages.length && (
          <div className="welcome">
            <h2>Задайте вопрос по материалам курса</h2>
            <p className="muted">
              Помощник ищет ответ в учебных материалах курса. Готовые решения учебных работ он не выдает, а помогает
              разобраться, как их выполнить. Прошлый разговор сохраняется в списке диалогов.
            </p>
            <div className="examples">
              {EXAMPLES.map((q) => (
                <button key={q} className="chip" onClick={() => void send(q)}>
                  {q}
                </button>
              ))}
            </div>
          </div>
        )}
        {messages.map((m, i) =>
          m.author === 'student' ? (
            <div key={i} className="bubble">
              {m.text}
            </div>
          ) : (
            <article key={i} className={`answer ${m.kind}`} aria-busy={m.streaming}>
              <header className="answer-head">
                <span className="answer-who">Помощник</span>
                {m.tutorMode && <span className="tag tutor">Режим наставника</span>}
                {m.kind === 'no_answer' && <span className="tag">Нет в материалах курса</span>}
                {m.kind === 'refusal' && <span className="tag warn">Вне рамок курса</span>}
              </header>
              {m.text ? (
                <AnswerText text={m.text} sources={m.sources} />
              ) : m.streaming ? (
                <p className="muted typing">Ищу ответ в материалах курса…</p>
              ) : (
                m.kind === 'answer' && <p className="muted">Ответ не получен. Задайте вопрос ещё раз.</p>
              )}
              {m.error && <p className="error">{m.error}</p>}
              {m.kind === 'answer' && !m.streaming && m.id && (
                <div className="answer-actions">
                  <button className="btn small" aria-pressed={m.rating === 1} onClick={() => void rate(i, 1)}>
                    Полезно
                  </button>
                  <button className="btn small" aria-pressed={m.rating === -1} onClick={() => void rate(i, -1)}>
                    Неполезно
                  </button>
                  {m.sources[0]?.topic_id && topicNumber(m.sources[0].topic_id) && (
                    <button className="check-link" onClick={() => onCheckTopic(m.sources[0].topic_id!)}>
                      Проверить себя по теме {topicNumber(m.sources[0].topic_id)} →
                    </button>
                  )}
                </div>
              )}
            </article>
          ),
        )}
        <div ref={endRef} />
      </div>
      </div>
      <form className="composer" onSubmit={onSubmit}>
        <p className="composer-note">Помощник отвечает только по материалам курса</p>
        <div className="composer-row">
          <textarea
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            onKeyDown={onKey}
            placeholder="Задайте вопрос по материалам курса…"
            rows={2}
            maxLength={1000}
            aria-label="Вопрос"
          />
          <button className="btn primary" disabled={busy || !question.trim()}>
            Отправить
          </button>
        </div>
      </form>
    </section>
  );
}
