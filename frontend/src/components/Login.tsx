import { type FormEvent, useState } from 'react';
import { api } from '../api';
import type { Session } from '../types';

export default function Login({ onSignIn }: { onSignIn: (s: Session) => void }) {
  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [login, setLogin] = useState('');
  const [password, setPassword] = useState('');
  const [consent, setConsent] = useState(false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError('');
    if (mode === 'register' && !consent) {
      setError('Для регистрации необходимо согласие на обработку персональных данных');
      return;
    }
    setBusy(true);
    try {
      const body = mode === 'register' ? { login, password, consent } : { login, password };
      onSignIn(await api<Session>(`/api/auth/${mode}`, { body }));
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="login-page">
      <aside className="login-hero">
        <div className="login-kicker">09.03.03 · Прикладная информатика</div>
        <h1 id="login-title" className="login-title">
          Помощник по курсу
          <span>«Проектирование информационных систем»</span>
        </h1>
        <p className="login-lead">
          Ответы по материалам курса со ссылками на источники, тесты и задания «Найди ошибку».
        </p>
        <div className="login-orb" />
      </aside>
      <section className="login-card" aria-label="Личный кабинет">
        <div className="brand-mark" aria-hidden="true">
          ПИС
        </div>
        <h2 className="login-card-title">Личный кабинет</h2>
        <div className="segmented" role="tablist">
          <button role="tab" aria-selected={mode === 'login'} onClick={() => setMode('login')}>
            Вход
          </button>
          <button role="tab" aria-selected={mode === 'register'} onClick={() => setMode('register')}>
            Регистрация
          </button>
        </div>
        <form onSubmit={submit} className="form">
          <label>
            Логин
            <input value={login} onChange={(e) => setLogin(e.target.value)} autoComplete="username" required />
          </label>
          <label>
            Пароль
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
              minLength={mode === 'register' ? 8 : undefined}
              required
            />
          </label>
          {mode === 'register' && (
            <>
              <p className="hint">Логин – латинские буквы, цифры, точка, дефис или подчеркивание. Пароль – не короче 8 символов.</p>
              <label className="checkbox">
                <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
                <span>
                  Согласен на обработку персональных данных: логина и сведений об учебной активности в помощнике
                  (Федеральный закон № 152-ФЗ). Фамилия и контактные данные не запрашиваются.
                </span>
              </label>
            </>
          )}
          {error && (
            <p className="error" role="alert">
              {error}
            </p>
          )}
          <button className="btn primary wide" disabled={busy}>
            {mode === 'login' ? 'Войти' : 'Зарегистрироваться'}
          </button>
        </form>
      </section>
    </main>
  );
}
