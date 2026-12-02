export interface Toast {
  id: string;
  title: string;
}

export default function Toasts({ items }: { items: Toast[] }) {
  return (
    <div className="toasts" role="status" aria-live="polite">
      {items.map((t) => (
        <div key={t.id} className="toast">
          <span className="toast-badge" aria-hidden="true">★</span>
          <div>
            <div className="toast-label">Новое достижение</div>
            <div className="toast-title">{t.title}</div>
          </div>
        </div>
      ))}
    </div>
  );
}
