import { useEffect, useState } from 'react';
import { api, stream } from '../api';
import type { AttemptResult, Course, NewAchievement, Source, Task, Zone } from '../types';
import AnswerText from './AnswerText';

// разделы заданий – нотации курса в порядке их изучения
const NOTATIONS = ['IDEF0', 'DFD', 'IDEF3', 'BPMN', 'ER', 'IDEF1X', 'UML'];

// подсказки направляют внимание на правило нотации, не называя ошибочный элемент
const HINTS: Record<string, string> = {
  'idef0_control_bottom.svg': 'Проверьте, с какой стороны блока входят управления и механизмы.',
  'idef0_output_left.svg': 'Проверьте, с какой стороны блок выдает результат.',
  'idef0_mechanism_out.svg': 'Проверьте направление каждой стрелки относительно блока.',
  'dfd_store_to_store.svg': 'Проверьте, между какими элементами может проходить поток данных.',
  'dfd_external_to_store.svg': 'Проверьте, с какими элементами может обмениваться данными хранилище.',
  'dfd_black_hole.svg': 'Проверьте, есть ли у каждого процесса и входные, и выходные потоки.',
  'idef3_junction_mismatch.svg': 'Сравните типы перекрестков, которые открывают и закрывают параллельные ветви.',
  'idef3_junction_single.svg': 'Вспомните, в каких местах процесса ставят перекресток.',
  'idef3_duplicate_number.svg': 'Проверьте номера единиц работы.',
  'bpmn_end_event.svg': 'Вспомните, какие потоки могут выходить из конечного события.',
  'bpmn_start_incoming.svg': 'Вспомните, может ли поток управления входить в стартовое событие.',
  'bpmn_pools.svg': 'Вспомните, какие потоки могут пересекать границу пула.',
  'er_many_to_many.svg': 'Вспомните, как в логической модели представляют связь «многие-ко-многим».',
  'er_cardinality.svg': 'Сверьте, у какой сущности должна стоять «воронья лапка».',
  'er_chen_relationship.svg': 'Вспомните, какими фигурами в нотации Чена изображают сущности, связи и атрибуты.',
  'idef1x_dependent_entity.svg': 'Вспомните, как в IDEF1X отличают зависимую сущность от независимой.',
  'idef1x_missing_fk.svg': 'Проверьте, перешел ли ключ родителя в сущность-потомка.',
  'idef1x_relationship_line.svg': 'Сопоставьте вид линии связи и место внешнего ключа в потомке.',
  'uml_actor_inside.svg': 'Проверьте, где располагаются акторы относительно границы системы.',
  'uml_composition_end.svg': 'Вспомните, у какого класса рисуют ромб композиции.',
  'uml_generalization.svg': 'Вспомните, у какого класса рисуют треугольник обобщения.',
};

const hintFor = (task: Task) =>
  HINTS[(task.image ?? '').split('/').pop() ?? ''] ?? 'Сверьте элементы диаграммы с правилами нотации.';

export default function FindError({ course, onAchievements }: { course: Course; onAchievements: (a: NewAchievement[]) => void }) {
  const [tasks, setTasks] = useState<Task[]>([]);
  const [section, setSection] = useState('all');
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

  const scope = section === 'all' ? tasks : tasks.filter((t) => t.notation === section);
  const pending = scope.filter((t) => !t.solved);
  const list = review ? scope : pending;
  const pinned = shownId != null ? tasks.find((t) => t.id === shownId) : undefined;
  const task = result && pinned ? pinned : list[index];
  const solvedCount = scope.filter((t) => t.solved).length;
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
      setIndex((i) => (i + 1) % scope.length);
      return;
    }
    if (correct) {
      setIndex((i) => (i >= pending.length ? 0 : i));
      return;
    }
    setIndex(pending.length ? (Math.max(pos, 0) + 1) % pending.length : 0);
  }

  function pick(value: string) {
    setSection(value);
    setIndex(0);
    setReview(false);
    resetAnswer();
  }

  const sections = (
    <div className="topic-chips" role="tablist" aria-label="Разделы по нотациям">
      {[{ id: 'all', items: tasks }, ...NOTATIONS.map((n) => ({ id: n, items: tasks.filter((t) => t.notation === n) }))]
        .filter((s) => s.items.length)
        .map((s) => (
          <button key={s.id} role="tab" aria-selected={section === s.id} className="chip" onClick={() => pick(s.id)}>
            {s.id === 'all' ? 'Все' : s.id} · {s.items.filter((t) => t.solved).length}/{s.items.length}
          </button>
        ))}
    </div>
  );

  if (!tasks.length) return <p className="muted pad">Загрузка заданий…</p>;
  if (!task) {
    return (
      <section className="page" aria-label="Задание «Найди ошибку»">
        <h1 className="page-title">Найди ошибку</h1>
        {sections}
        <div className="card result-card">
          <h2>
            {section === 'all' ? 'Все разделы' : `Раздел ${section}`}: решено {solvedCount} из {scope.length}
          </h2>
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
      <h1 className="page-title">Найди ошибку</h1>
      {sections}
      <p className="topic-caption">
        Тема {topic?.number} · нотация {task.notation} · решено {solvedCount} из {scope.length}
      </p>
      <span className="bar progress-line">
        <span style={{ width: `${(100 * solvedCount) / scope.length}%` }} />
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
              {hint ? <p className="hint-box">{hintFor(task)}</p> : null}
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
              {hint && <p className="hint-box">{hintFor(task)}</p>}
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
