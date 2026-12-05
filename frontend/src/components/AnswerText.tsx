import { Fragment, useState } from 'react';
import { createPortal } from 'react-dom';
import { sourceLabel, toBlocks, toInline } from '../text';
import type { Source } from '../types';

function Cite({ n, label, bad }: { n: number; label: string; bad?: boolean }) {
  const [box, setBox] = useState<{ x: number; y: number } | null>(null);
  const place = (el: HTMLElement) => {
    const r = el.getBoundingClientRect();
    setBox({ x: r.left + r.width / 2, y: r.top });
  };
  return (
    <sup
      className={bad ? 'cite bad' : 'cite'}
      aria-label={label}
      onMouseEnter={(e) => place(e.currentTarget)}
      onMouseLeave={() => setBox(null)}
      onFocus={(e) => place(e.currentTarget)}
      onBlur={() => setBox(null)}
      tabIndex={0}
    >
      {n}
      {box &&
        createPortal(
          <span className="cite-tip" role="tooltip" style={{ left: box.x, top: box.y }}>
            {label}
          </span>,
          document.body,
        )}
    </sup>
  );
}

function InlineText({ text, sources }: { text: string; sources: Source[] }) {
  return (
    <>
      {toInline(text).map((part, i) => {
        if (part.type === 'bold') return <strong key={i}>{part.value}</strong>;
        if (part.type === 'text') return <Fragment key={i}>{part.value}</Fragment>;
        const src = sources.find((s) => s.n === part.n);
        return <Cite key={i} n={part.n} bad={!src} label={src ? sourceLabel(src) : 'Источник не найден'} />;
      })}
    </>
  );
}

export default function AnswerText({ text, sources }: { text: string; sources: Source[] }) {
  return (
    <div className="answer-text">
      {toBlocks(text).map((b, i) =>
        b.type === 'p' ? (
          <p key={i}>
            <InlineText text={b.text} sources={sources} />
          </p>
        ) : b.type === 'ul' ? (
          <ul key={i}>
            {b.items.map((item, j) => (
              <li key={j}>
                <InlineText text={item} sources={sources} />
              </li>
            ))}
          </ul>
        ) : (
          <ol key={i}>
            {b.items.map((item, j) => (
              <li key={j}>
                <InlineText text={item} sources={sources} />
              </li>
            ))}
          </ol>
        ),
      )}
    </div>
  );
}
