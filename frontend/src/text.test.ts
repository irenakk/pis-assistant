import { describe, expect, it } from 'vitest';
import { parseSseBlock } from './api';
import { plural, sourceLabel, toBlocks, toInline } from './text';

describe('разметка ответа', () => {
  it('выделяет ссылки на источники и полужирный текст', () => {
    expect(toInline('Каскадная модель [1] и **спиральная** [2].')).toEqual([
      { type: 'text', value: 'Каскадная модель ' },
      { type: 'cite', n: 1 },
      { type: 'text', value: ' и ' },
      { type: 'bold', value: 'спиральная' },
      { type: 'text', value: ' ' },
      { type: 'cite', n: 2 },
      { type: 'text', value: '.' },
    ]);
  });

  it('группирует строки списков', () => {
    expect(toBlocks('Этапы:\n1. Подготовка\n2. Открытие\n\n- открытые\n- закрытые')).toEqual([
      { type: 'p', text: 'Этапы:' },
      { type: 'ol', items: ['Подготовка', 'Открытие'] },
      { type: 'ul', items: ['открытые', 'закрытые'] },
    ]);
  });

  it('подписывает источник страницей или разделом', () => {
    expect(sourceLabel({ n: 1, document: 'РПД', section: null, page: 6, topic_id: 1 })).toBe('РПД, с. 6');
    expect(sourceLabel({ n: 2, document: 'Семинар 1', section: 'Модели ЖЦ', page: null, topic_id: null })).toBe(
      'Семинар 1, Модели ЖЦ',
    );
  });

  it('согласует существительное с числом', () => {
    expect([1, 2, 5, 11, 22].map((n) => plural(n, 'день', 'дня', 'дней'))).toEqual([
      'день',
      'дня',
      'дней',
      'дней',
      'дня',
    ]);
  });
});

describe('поток SSE', () => {
  it('разбирает событие и данные', () => {
    expect(parseSseBlock('event: token\ndata: {"t": "Каскадная"}')).toEqual({ event: 'token', data: { t: 'Каскадная' } });
    expect(parseSseBlock(': комментарий')).toBeNull();
  });
});
