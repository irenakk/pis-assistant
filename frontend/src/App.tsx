import { useCallback, useEffect, useState } from 'react';
import { api, loadSession, saveSession, setToken } from './api';
import Login from './components/Login';
import StudentApp from './components/StudentApp';
import TeacherApp from './components/TeacherApp';
import Toasts, { type Toast } from './components/Toasts';
import type { NewAchievement, Session } from './types';

export default function App() {
  const [session, setSession] = useState<Session | null>(loadSession);
  const [toasts, setToasts] = useState<Toast[]>([]);

  const signIn = (s: Session) => {
    setToken(s.token);
    saveSession(s);
    setSession(s);
  };

  const signOut = useCallback(() => {
    setToken('');
    saveSession(null);
    setSession(null);
  }, []);

  // сохраненный токен мог истечь – проверяем его при загрузке страницы
  useEffect(() => {
    if (session) api('/api/auth/me').catch(() => signOut());
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const notify = useCallback((items: NewAchievement[]) => {
    const fresh = items.map((a) => ({ id: `${a.code}-${Date.now()}`, title: a.title }));
    setToasts((t) => [...t, ...fresh]);
    window.setTimeout(() => setToasts((t) => t.filter((x) => !fresh.includes(x))), 5000);
  }, []);

  if (!session) return <Login onSignIn={signIn} />;
  return (
    <>
      {session.role === 'teacher' ? (
        <TeacherApp session={session} onSignOut={signOut} />
      ) : (
        <StudentApp session={session} onSignOut={signOut} notify={notify} />
      )}
      <Toasts items={toasts} />
    </>
  );
}
