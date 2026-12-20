import { plural } from '../text';
import type { Progress } from '../types';

export default function ProgressView({ progress, onTopic }: { progress: Progress | null; onTopic: (id: number) => void }) {
  if (!progress) return <p className="muted pad">Загрузка…</p>;
  const received = progress.achievements.filter((a) => a.received).length;
  return (
    <section className="page" aria-label="Прогресс и достижения">
      <h1 className="page-title">Прогресс по курсу</h1>
      <div className="kpis">
        <div className="kpi">
          <div className="kpi-value">{progress.percent}%</div>
          <div className="kpi-label">заданий курса выполнено</div>
        </div>
        <div className="kpi">
          <div className="kpi-value">{progress.streak}</div>
          <div className="kpi-label">{plural(progress.streak, 'день', 'дня', 'дней')} занятий подряд</div>
        </div>
        <div className="kpi">
          <div className="kpi-value">
            {received} из {progress.achievements.length}
          </div>
          <div className="kpi-label">достижений получено</div>
        </div>
      </div>
      <div className="card">
        <h2>Темы курса</h2>
        <table className="table progress-table">
          <thead>
            <tr>
              <th>Тема</th>
              <th className="count">Выполнено заданий</th>
              <th className="w40">Прогресс</th>
            </tr>
          </thead>
          <tbody>
            {progress.topics.map((t) => (
              <tr key={t.topic_id}>
                <td>
                  <button className="link" onClick={() => onTopic(t.topic_id)}>
                    {t.number}. {t.title}
                  </button>
                </td>
                <td className="count">
                  {t.solved} из {t.tasks}
                </td>
                <td>
                  <span className="bar">
                    <span style={{ width: `${t.percent}%` }} />
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="card">
        <h2>Достижения</h2>
        <div className="achievements">
          {progress.achievements.map((a) => (
            <div key={a.code} className={a.received ? 'achievement on' : 'achievement'}>
              <span className="badge big" aria-hidden="true">
                {a.received ? '★' : '☆'}
              </span>
              <div>
                <div className="achievement-title">{a.title}</div>
                <div className="muted small">
                  {a.received && a.received_at
                    ? `Получено ${new Date(a.received_at).toLocaleDateString('ru-RU')}`
                    : a.condition}
                </div>
              </div>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
