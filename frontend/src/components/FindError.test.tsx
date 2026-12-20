// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { api } from '../api';
import type { Course, Task } from '../types';
import FindError from './FindError';

vi.mock('../api', () => ({ api: vi.fn(), stream: vi.fn() }));
const mockApi = vi.mocked(api);

const course: Course = { id: 1, title: 'ПИС', program: '09.03.03', topics: [{ id: 3, number: 3, title: 'Моделирование процессов' }] };

const zone = (label: string, x: number) => JSON.stringify({ label, x, y: 0.2, w: 0.2, h: 0.2 });

const task = (id: number, notation: string, image: string, solved = false): Task => ({
  id,
  topic_id: 3,
  kind: 'find_error',
  answer_type: 'single',
  notation,
  section: 'topic',
  set_title: null,
  prompt: 'Найдите элемент, нарушающий правила нотации',
  image: `/api/static/${image}`,
  solved,
  options: [
    { id: id * 10 + 1, text_or_area: zone('Конечное событие', 0.1) },
    { id: id * 10 + 2, text_or_area: zone('Задача', 0.5) },
  ],
});

const TASKS = [
  task(1, 'IDEF0', 'idef0_control_bottom.svg', true),
  task(2, 'IDEF0', 'idef0_output_left.svg'),
  task(3, 'BPMN', 'bpmn_end_event.svg'),
];

beforeEach(() => {
  mockApi.mockReset();
  mockApi.mockImplementation(async (path: string) => {
    if (path === '/api/tasks?kind=find_error') return TASKS;
    if (path === '/api/tasks/3/attempt')
      return { correct: true, correct_option_id: 31, explanation: 'Из конечного события поток не выходит.', achievements: [] };
    throw new Error(`unexpected ${path}`);
  });
});
afterEach(cleanup);

const chips = () => within(screen.getByRole('tablist')).getAllByRole('tab').map((t) => t.textContent);

describe('экран «Найди ошибку»', () => {
  it('показывает разделы только для нотаций с заданиями и число решенных в каждом', async () => {
    render(<FindError course={course} onAchievements={() => undefined} />);
    await screen.findByText('Найди ошибку');
    expect(chips()).toEqual(['Все · 1/3', 'IDEF0 · 1/2', 'BPMN · 0/1']);
    expect(screen.getByText(/нотация IDEF0 · решено 1 из 3/)).toBeTruthy();

    fireEvent.click(screen.getByRole('tab', { name: 'BPMN · 0/1' }));
    expect(screen.getByText(/нотация BPMN · решено 0 из 1/)).toBeTruthy();
  });

  it('дает подсказку к заданию и засчитывает найденную ошибку', async () => {
    const onAchievements = vi.fn();
    render(<FindError course={course} onAchievements={onAchievements} />);
    fireEvent.click(await screen.findByRole('tab', { name: 'BPMN · 0/1' }));

    const hint = screen.getByRole('button', { name: 'Подсказка' }) as HTMLButtonElement;
    fireEvent.click(hint);
    expect(screen.getByText('Вспомните, какие потоки могут выходить из конечного события.')).toBeTruthy();
    expect(hint.disabled).toBe(true);

    fireEvent.click(screen.getByRole('button', { name: 'Конечное событие' }));
    await screen.findByText('Верно!');
    expect(mockApi).toHaveBeenCalledWith('/api/tasks/3/attempt', { body: { option_id: 31 } });
    expect(screen.getByRole('button', { name: 'Конечное событие' }).className).toContain('right');
    expect(chips()).toEqual(['Все · 2/3', 'IDEF0 · 1/2', 'BPMN · 1/1']);
    expect(onAchievements).toHaveBeenCalledWith([]);
  });
});
