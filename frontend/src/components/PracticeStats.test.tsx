// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import type { PracticeStats as Practice } from '../types';
import PracticeStats from './PracticeStats';

const practice: Practice = {
  by_type: [
    { kind: 'single', attempts: 8, correct: 6, avg_score: null },
    { kind: 'multi', attempts: 4, correct: 1, avg_score: null },
    { kind: 'text', attempts: 5, correct: 2, avg_score: 0.514 },
    { kind: 'find_error', attempts: 0, correct: 0, avg_score: null },
  ],
  hardest: [
    { prompt: 'Что входит в ТЗ?', answer_type: 'single', attempts: 3, correct: 0, common_wrong: 'Смета', common_wrong_count: 2, avg_score: null },
    { prompt: 'Какие нотации структурные?', answer_type: 'multi', attempts: 2, correct: 0, common_wrong: null, common_wrong_count: 0, avg_score: null },
    { prompt: 'Что такое пул?', answer_type: 'text', attempts: 2, correct: 1, common_wrong: null, common_wrong_count: 0, avg_score: 0.41 },
  ],
  rejected_text: Array.from({ length: 6 }, (_, i) => ({
    date: '2026-12-10',
    question: 'Что такое пул?',
    answer: `Ответ ${i + 1}`,
    score: 0.3,
  })),
};

afterEach(cleanup);

describe('статистика самопроверки', () => {
  it('выводит долю верных по способам ответа и частую ошибку трудных вопросов', () => {
    render(<PracticeStats practice={practice} />);
    const multi = screen.getAllByText('Несколько вариантов')[0].closest('tr')!;
    expect([...multi.querySelectorAll('td')].map((td) => td.textContent)).toEqual(['Несколько вариантов', '4', '1', '25%', '—']);
    const text = screen.getAllByText('Ответ своими словами')[0].closest('tr')!;
    expect(text.textContent).toContain('51%');
    const empty = screen.getByText('«Найди ошибку»').closest('tr')!;
    expect(empty.textContent).toContain('—');

    expect(screen.getByText('«Смета» · 2')).toBeTruthy();
    expect(screen.getByText('отмечены не все верные варианты')).toBeTruthy();
    expect(screen.getByText('средняя близость 41%')).toBeTruthy();
  });

  it('показывает пять последних не засчитанных ответов и раскрывает остальные', () => {
    render(<PracticeStats practice={practice} />);
    expect(screen.getAllByText(/^Ответ \d$/)).toHaveLength(5);
    fireEvent.click(screen.getByRole('button', { name: 'Показать все (6)' }));
    expect(screen.getAllByText(/^Ответ \d$/)).toHaveLength(6);
  });
});
