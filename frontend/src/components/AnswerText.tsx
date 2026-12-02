import { Fragment } from 'react';
import { sourceLabel, toBlocks, toInline } from '../text';
import type { Source } from '../types';

function InlineText({ text, sources }: { text: string; sources: Source[] }) {
  return (
    <>
      {toInline(text).map((part, i) => {
        if (part.type === 'bold') return <strong key={i}>{part.value}</strong>;
        if (part.type === 'text') return <Fragment key={i}>{part.value}</Fragment>;
        const src = sources.find((s) => s.n === part.n);
        return (
          <sup key={i} className={src ? 'cite' : 'cite bad'} title={src ? sourceLabel(src) : 'Источник не найден'}>
            {part.n}
          </sup>
        );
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
