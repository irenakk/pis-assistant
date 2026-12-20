// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { api } from '../api';
import type { Course, Task } from '../types';
import Quiz from './Quiz';

vi.mock('../api', () => ({ api: vi.fn() }));
const mockApi = vi.mocked(api);

const course: Course = { id: 1, title: 'ПИС', program: '09.03.03', topics: [{ id: 1, number: 1, title: 'Модели ЖЦ' }] };

const task = (patch: Partial<Task>): Task => ({
  id: 0,
  topic_id: 1,
  kind: 'quiz',
  answer_type: 'single',
  notation: null,
  section: 'topic',
  set_title: 'Тест 1',
  prompt: '',
  image: null,
  solved: false,
  options: [],
  ...patch,
});

const TASKS = [
  task({
    id: 10,
    answer_type: 'multi',
    prompt: 'Какие модели жизненного цикла итерационные?',
    options: [
      { id: 101, text_or_area: 'Спиральная' },
      { id: 102, text_or_area: 'Каскадная' },
      { id: 103, text_or_area: 'Инкрементная' },
    ],
  }),
  task({ id: 11, answer_type: 'text', prompt: 'Чем пул отличается от дорожки?' }),
];

function renderQuiz() {
  render(<Quiz course={course} topicId={1} onTopic={() => undefined} onAchievements={() => undefined} />);
  return screen.findByText('Тест 1');
}

beforeEach(() => {
  mockApi.mockReset();
  mockApi.mockImplementation(async (path: string) => {
    if (path.startsWith('/api/tasks?')) return TASKS;
    if (path.endsWith('/attempt-multi'))
      return { correct: false, correct_option_id: null, correct_option_ids: [101, 103], explanation: 'Каскадная модель линейна.', achievements: [] };
    if (path.endsWith('/attempt-text'))
      return {
        correct: true,
        correct_option_id: null,
        explanation: '',
        score: 0.85,
        feedback: 'Ответ раскрывает различие.',
        reference_answer: 'Пулы – участники процесса, дорожки – исполнители внутри участника.',
        achievements: [],
      };
    throw new Error(`unexpected ${path}`);
  });
});
afterEach(cleanup);

describe('экран тестов', () => {
  it('вопрос с несколькими вариантами отправляет весь отмеченный набор и подсвечивает ошибки', async () => {
    fireEvent.click(await renderQuiz());
    expect(screen.getByText('Несколько вариантов')).toBeTruthy();
    const check = screen.getByRole('button', { name: 'Проверить ответ' }) as HTMLButtonElement;
    expect(check.disabled).toBe(true);

    const spiral = screen.getByRole('button', { name: /Спиральная/ });
    const cascade = screen.getByRole('button', { name: /Каскадная/ });
    fireEvent.click(spiral);
    fireEvent.click(cascade);
    expect(spiral.getAttribute('aria-pressed')).toBe('true');
    fireEvent.click(check);

    await screen.findByText('Неверно.');
    expect(mockApi).toHaveBeenCalledWith('/api/tasks/10/attempt-multi', { body: { option_ids: [101, 102] } });
    expect(spiral.className).toContain('right');
    expect(cascade.className).toContain('wrong');
    expect(screen.getByRole('button', { name: /Инкрементная/ }).className).toContain('right');
    expect(screen.getByText(/Каскадная модель линейна/)).toBeTruthy();
  });

  it('ответ своими словами показывает близость к эталону и эталон преподавателя', async () => {
    fireEvent.click(await renderQuiz());
    fireEvent.click(screen.getByRole('button', { name: /Спиральная/ }));
    fireEvent.click(screen.getByRole('button', { name: 'Проверить ответ' }));
    fireEvent.click(await screen.findByRole('button', { name: /Следующий вопрос/ }));

    expect(screen.getByText('Ответ своими словами')).toBeTruthy();
    fireEvent.change(screen.getByLabelText('Ответ на вопрос'), { target: { value: '  Пул – участник, дорожка – исполнитель  ' } });
    fireEvent.click(screen.getByRole('button', { name: 'Проверить ответ' }));

    await screen.findByText('Верно!');
    expect(mockApi).toHaveBeenCalledWith('/api/tasks/11/attempt-text', {
      body: { answer_text: 'Пул – участник, дорожка – исполнитель' },
    });
    expect(screen.getByText('близость к эталону 85%')).toBeTruthy();
    expect(screen.getByText('Эталонный ответ преподавателя')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Завершить тест' }));
    await waitFor(() => expect(screen.getByText('Тест 1: 1 из 2')).toBeTruthy());
  });
});
