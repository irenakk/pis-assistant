// Разметка ответа помощника: абзацы, списки, выделение и ссылки на источники вида [1].
import type { Source } from './types';

export type Inline = { type: 'text'; value: string } | { type: 'bold'; value: string } | { type: 'cite'; n: number };

export type Block = { type: 'p'; text: string } | { type: 'ul' | 'ol'; items: string[] };

const BULLET = /^\s*[-*•]\s+/;
const NUMBERED = /^\s*\d+[.)]\s+/;

export function toBlocks(text: string): Block[] {
  const blocks: Block[] = [];
  for (const line of text.replace(/\r/g, '').split('\n')) {
    if (!line.trim()) continue;
    const type = BULLET.test(line) ? 'ul' : NUMBERED.test(line) ? 'ol' : 'p';
    const content = line.replace(type === 'ul' ? BULLET : NUMBERED, '').trim();
    const last = blocks[blocks.length - 1];
    if (type === 'p') blocks.push({ type: 'p', text: line.trim() });
    else if (last && last.type === type) last.items.push(content);
    else blocks.push({ type, items: [content] });
  }
  return blocks;
}

export function toInline(text: string): Inline[] {
  const out: Inline[] = [];
  const re = /\*\*(.+?)\*\*|\[(\d{1,2})\]/g;
  let pos = 0;
  for (const m of text.matchAll(re)) {
    if (m.index > pos) out.push({ type: 'text', value: text.slice(pos, m.index) });
    if (m[1] !== undefined) out.push({ type: 'bold', value: m[1] });
    else out.push({ type: 'cite', n: Number(m[2]) });
    pos = m.index + m[0].length;
  }
  if (pos < text.length) out.push({ type: 'text', value: text.slice(pos) });
  return out;
}

export function sourceLabel(s: Source): string {
  const parts = [s.document];
  if (s.page) parts.push(`с. ${s.page}`);
  else if (s.section) parts.push(s.section.length > 40 ? `${s.section.slice(0, 40)}…` : s.section);
  return parts.join(', ');
}

export function plural(n: number, one: string, few: string, many: string): string {
  const m10 = n % 10;
  const m100 = n % 100;
  if (m10 === 1 && m100 !== 11) return one;
  if (m10 >= 2 && m10 <= 4 && (m100 < 12 || m100 > 14)) return few;
  return many;
}
