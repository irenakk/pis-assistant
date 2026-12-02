import { plural } from '../text';
import type { Progress } from '../types';

export default function Sidebar({ progress, onTopic }: { progress: Progress | null; onTopic: (id: number) => void }) {
  const received = progress?.achievements.filter((a) => a.received) ?? [];
  return (
    <aside className="sidebar" aria-label="Темы курса и прогресс">
      <h2 className="side-title">Темы курса</h2>
      <ol className="topic-list">
        {progress?.topics.map((t) => (
          <li key={t.topic_id}>
            <button className="topic" onClick={() => onTopic(t.topic_id)} title={`Проверить себя по теме ${t.number}`}>
              <span className="topic-name">
                {t.number}. {t.title}
              </span>
              <span className="bar" aria-label={`Выполнено ${t.percent}%`}>
                <span style={{ width: `${t.percent}%` }} />
              </span>
            </button>
          </li>
        ))}
      </ol>
      {progress && (
        <section className="side-card" aria-label="Серия занятий и достижения">
          <div className="side-stat">
            Серия занятий: <strong>{progress.streak}</strong> {plural(progress.streak, 'день', 'дня', 'дней')}
          </div>
          <div className="side-stat">
            Достижения: <strong>{received.length}</strong> из {progress.achievements.length}
          </div>
          <div className="badges">
            {[...progress.achievements]
              .sort((a, b) => Number(b.received) - Number(a.received))
              .slice(0, 5)
              .map((a) => (
                <span key={a.code} className={a.received ? 'badge on' : 'badge'} title={`${a.title}: ${a.condition}`}>
                  {a.received ? '★' : ''}
                </span>
              ))}
          </div>
        </section>
      )}
    </aside>
  );
}
