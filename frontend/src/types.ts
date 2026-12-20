// Типы данных API помощника (соответствуют ответам серверной части).

export type Role = 'student' | 'teacher';

export interface Session {
  token: string;
  role: Role;
  login: string;
}

export interface Topic {
  id: number;
  number: number;
  title: string;
}

export interface Course {
  id: number;
  title: string;
  program: string;
  topics: Topic[];
}

export interface TopicProgress {
  topic_id: number;
  number: number;
  title: string;
  tasks: number;
  solved: number;
  percent: number;
}

export interface Achievement {
  code: string;
  title: string;
  condition: string;
  received: boolean;
  received_at: string | null;
}

export interface Progress {
  topics: TopicProgress[];
  percent: number;
  streak: number;
  achievements: Achievement[];
}

export interface NewAchievement {
  code: string;
  title: string;
}

export interface Source {
  n: number;
  document: string;
  section: string | null;
  page: number | null;
  topic_id: number | null;
}

export type MessageKind = 'question' | 'answer' | 'no_answer' | 'refusal';

export interface ChatMessage {
  id?: number;
  author: 'student' | 'assistant';
  kind: MessageKind;
  text: string;
  rating?: number | null;
  sources: Source[];
  streaming?: boolean;
  tutorMode?: boolean;
  error?: string;
}

export interface TaskOption {
  id: number;
  text_or_area: string;
}

export type AnswerType = 'single' | 'multi' | 'text';

export type TaskSection = 'topic' | 'credit' | 'exam';

export interface Task {
  id: number;
  topic_id: number;
  kind: 'quiz' | 'find_error';
  answer_type: AnswerType;
  notation: string | null;
  section: TaskSection;
  set_title: string | null;
  prompt: string;
  image: string | null;
  solved: boolean;
  options: TaskOption[];
}

export interface DialogSummary {
  id: number;
  started_at: string;
  preview: string;
}

export interface AttemptResult {
  correct: boolean;
  correct_option_id: number | null;
  correct_option_ids?: number[];
  explanation: string;
  score?: number | null;
  feedback?: string | null;
  reference_answer?: string | null;
  achievements: NewAchievement[];
}

export interface Zone {
  label: string;
  x: number;
  y: number;
  w: number;
  h: number;
}

export interface DocumentRow {
  id: number;
  title: string;
  file_type: string;
  topic: number | null;
  status: 'uploaded' | 'indexing' | 'indexed' | 'error';
  error: string | null;
  chunks: number;
}

export interface TopicStat {
  number: number;
  title: string;
  questions: number;
  quiz: number;
  quiz_correct: number;
  find_error: number;
  find_error_correct: number;
}

export interface TeacherStats {
  questions: number;
  answers: number;
  no_answer: number;
  refusals: number;
  rated: number;
  students: number;
  helpful_share: number | null;
  per_day: { day: string; count: number }[];
  per_week: { week: string; count: number }[];
  top_topics: { number: number; title: string; count: number }[];
  topics: TopicStat[];
  unanswered: { date: string; question: string }[];
  practice: PracticeStats;
}

/** Самопроверка в статистике преподавателя: итоги по способам ответа, трудные вопросы, не засчитанные ответы. */
export interface PracticeStats {
  by_type: { kind: AnswerType | 'find_error'; attempts: number; correct: number; avg_score: number | null }[];
  hardest: {
    prompt: string;
    answer_type: AnswerType;
    attempts: number;
    correct: number;
    common_wrong: string | null;
    common_wrong_count: number;
    avg_score: number | null;
  }[];
  rejected_text: { date: string; question: string; answer: string; score: number | null }[];
}

export interface TaskDraft {
  topic_number: number;
  kind: 'quiz';
  answer_type: AnswerType;
  section: TaskSection;
  set_title: string;
  prompt: string;
  reference_answer: string;
  options: { id?: number; text_or_area: string; is_correct?: boolean; explanation?: string }[];
}

/** Вопрос банка заданий в рабочем месте преподавателя: с правильными вариантами и пояснениями. */
export interface BankTask {
  id: number;
  topic_number: number;
  section: TaskSection;
  answer_type: AnswerType;
  set_title: string | null;
  prompt: string;
  reference_answer: string | null;
  attempts: number;
  options: { id: number; text_or_area: string; is_correct: boolean; explanation: string }[];
}
