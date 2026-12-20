import { useCallback, useEffect, useState } from 'react';
import { api } from '../api';
import type { Course, NewAchievement, Progress, Session } from '../types';
import Chat from './Chat';
import FindError from './FindError';
import Header, { useHashTab } from './Header';
import ProgressView from './ProgressView';
import Quiz from './Quiz';
import Sidebar from './Sidebar';

const TABS = ['chat', 'quiz', 'find-error', 'progress'] as const;
type Tab = (typeof TABS)[number];

interface Props {
  session: Session;
  onSignOut: () => void;
  notify: (items: NewAchievement[]) => void;
}

export default function StudentApp({ session, onSignOut, notify }: Props) {
  const [tab, setTab] = useHashTab<Tab>(TABS, 'chat');
  const [studyMenu, setStudyMenu] = useState(false);
  const [course, setCourse] = useState<Course | null>(null);
  const [progress, setProgress] = useState<Progress | null>(null);
  const [quizTopic, setQuizTopic] = useState<number | null>(null);

  const refresh = useCallback(() => {
    api<Progress>('/api/progress').then(setProgress).catch(() => undefined);
  }, []);

  useEffect(() => {
    api<Course>('/api/course').then(setCourse).catch(() => undefined);
    refresh();
  }, [refresh]);

  const onAchievements = useCallback(
    (items: NewAchievement[]) => {
      if (items.length) notify(items);
      refresh();
    },
    [notify, refresh],
  );

  const checkTopic = (topicId: number) => {
    setQuizTopic(topicId);
    setTab('quiz');
  };

  return (
    <div className={tab === 'chat' ? 'app app-fit' : 'app'}>
      <Header
        title="Помощник по курсу «ПИС»"
        login={session.login}
        tabs={[
          { id: 'chat', label: 'Диалог' },
          { id: 'quiz', label: 'Тесты' },
          { id: 'find-error', label: 'Найди ошибку' },
          { id: 'progress', label: 'Прогресс' },
        ]}
        active={tab}
        onTab={(next) => {
          if (next !== 'chat') setStudyMenu(false);
          setTab(next);
        }}
        onSignOut={onSignOut}
        onOpenMenu={tab === 'chat' ? () => setStudyMenu(true) : undefined}
        menuOpen={studyMenu}
      />
      <div className={tab === 'chat' ? 'layout with-sidebar' : 'layout'}>
        {tab === 'chat' && <Sidebar progress={progress} onTopic={checkTopic} />}
        <main className={tab === 'chat' ? 'content' : 'content reading'}>
          {!course ? (
            <p className="muted pad">Загрузка…</p>
          ) : tab === 'chat' ? (
            <Chat
              course={course}
              onAchievements={onAchievements}
              onCheckTopic={checkTopic}
              menuOpen={studyMenu}
              onMenuOpenChange={setStudyMenu}
            />
          ) : tab === 'quiz' ? (
            <Quiz course={course} topicId={quizTopic ?? course.topics[0]?.id} onTopic={setQuizTopic} onAchievements={onAchievements} />
          ) : tab === 'find-error' ? (
            <FindError course={course} onAchievements={onAchievements} />
          ) : (
            <ProgressView progress={progress} onTopic={checkTopic} />
          )}
        </main>
      </div>
    </div>
  );
}
