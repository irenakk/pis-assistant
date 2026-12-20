import { useEffect, useState } from 'react';

export interface TabDef<T extends string> {
  id: T;
  label: string;
}

interface Props<T extends string> {
  title: string;
  login: string;
  tabs: TabDef<T>[];
  active: T;
  onTab: (t: T) => void;
  onSignOut: () => void;
  /** На узком экране открывает список диалогов. Кнопка стоит в ряду разделов. */
  onOpenMenu?: () => void;
  menuOpen?: boolean;
}

export default function Header<T extends string>({
  title,
  login,
  tabs,
  active,
  onTab,
  onSignOut,
  onOpenMenu,
  menuOpen,
}: Props<T>) {
  const [menu, setMenu] = useState(false);
  return (
    <header className="topbar">
      <div className="brand">
        <span className="brand-logo" aria-hidden="true">
          П
        </span>
        <span className="brand-text">{title}</span>
      </div>
      <nav className="tabs" aria-label="Разделы">
        {onOpenMenu && (
          <button
            type="button"
            className="tab tab-burger"
            aria-label="Меню"
            aria-expanded={menuOpen}
            aria-controls="study-menu"
            onClick={onOpenMenu}
          >
            <span className="burger" aria-hidden="true">
              <span />
              <span />
              <span />
            </span>
          </button>
        )}
        {tabs.map((t) => (
          <button key={t.id} className="tab" aria-current={t.id === active ? 'page' : undefined} onClick={() => onTab(t.id)}>
            {t.label}
          </button>
        ))}
      </nav>
      <div className="account">
        <button className="avatar" aria-label={`Пользователь ${login}`} aria-expanded={menu} onClick={() => setMenu(!menu)}>
          {login.slice(0, 1).toUpperCase()}
        </button>
        {menu && (
          <div className="menu" role="menu">
            <div className="menu-login">{login}</div>
            <button role="menuitem" onClick={onSignOut}>
              Выйти
            </button>
          </div>
        )}
      </div>
    </header>
  );
}

/** Активный раздел хранится в адресе страницы (#/chat), поэтому работают кнопки «Назад» и закладки. */
export function useHashTab<T extends string>(tabs: readonly T[], fallback: T): [T, (t: T) => void] {
  const read = (): T => {
    const h = window.location.hash.replace(/^#\/?/, '') as T;
    return tabs.includes(h) ? h : fallback;
  };
  const [tab, setTab] = useState<T>(read);
  useEffect(() => {
    const onChange = () => setTab(read());
    window.addEventListener('hashchange', onChange);
    return () => window.removeEventListener('hashchange', onChange);
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  return [
    tab,
    (t: T) => {
      window.location.hash = `/${t}`;
      setTab(t);
    },
  ];
}
