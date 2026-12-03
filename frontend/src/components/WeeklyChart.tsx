// Линейный график числа вопросов. Подпись точки — день или начало недели.
type Point = { week?: string; day?: string; count: number };

export default function WeeklyChart({ data, label }: { data: Point[]; label: string }) {
  if (!data.length) return <p className="muted">Вопросов пока не было.</p>;
  const W = 640;
  const H = 220;
  const pad = { l: 40, r: 16, t: 16, b: 32 };
  const max = Math.max(...data.map((d) => d.count), 1);
  const step = Math.pow(10, Math.floor(Math.log10(max)));
  let top = Math.ceil(max / step) * step;
  if (top % 2) top += step === 1 ? 1 : 0; // средняя отметка оси – целое число вопросов
  const x = (i: number) => pad.l + (data.length === 1 ? (W - pad.l - pad.r) / 2 : (i * (W - pad.l - pad.r)) / (data.length - 1));
  const y = (v: number) => H - pad.b - (v / top) * (H - pad.t - pad.b);
  const ticks = [0, top / 2, top];
  const iso = (d: Point) => d.day ?? d.week ?? '';
  const caption = (d: Point) => new Date(iso(d)).toLocaleDateString('ru-RU', { day: '2-digit', month: '2-digit' });
  const every = data.length > 16 ? 5 : data.length > 8 ? 2 : 1;
  return (
    <svg className="chart" viewBox={`0 0 ${W} ${H}`} role="img" aria-label={label}>
      {ticks.map((t) => (
        <g key={t}>
          <line x1={pad.l} x2={W - pad.r} y1={y(t)} y2={y(t)} className="grid" />
          <text x={pad.l - 8} y={y(t) + 4} className="axis" textAnchor="end">
            {t}
          </text>
        </g>
      ))}
      <polyline className="line" fill="none" points={data.map((d, i) => `${x(i)},${y(d.count)}`).join(' ')} />
      {data.map((d, i) => (
        <g key={iso(d)}>
          <circle cx={x(i)} cy={y(d.count)} r={data.length > 20 ? 3 : 4.5} className="dot">
            <title>
              {caption(d)}: {d.count}
            </title>
          </circle>
          {i % every === 0 && (
            <text x={x(i)} y={H - 10} className="axis" textAnchor="middle">
              {caption(d)}
            </text>
          )}
        </g>
      ))}
    </svg>
  );
}
