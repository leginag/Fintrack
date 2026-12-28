import { Fragment, render } from 'preact';
import { useEffect, useState } from 'preact/hooks';
import './theme.css';
import { api, onUnauthorized } from './api.js';
import { OwnerSwitch } from './components.jsx';
import { Dashboard } from './views/Dashboard.jsx';
import { EtfDetail } from './views/EtfDetail.jsx';
import { Allocation } from './views/Allocation.jsx';
import { Compare } from './views/Compare.jsx';
import { Settings } from './views/Settings.jsx';
import { Login } from './views/Login.jsx';

const NAV = [
  { hash: '#/', label: 'Home', ico: '⌂' },
  { hash: '#/allocation', label: 'Allocation', ico: '◔' },
  { hash: '#/compare', label: 'Compare', ico: '⇄' },
  { hash: '#/settings', label: 'Settings', ico: '⚙' },
];

function useHashRoute() {
  const [hash, setHash] = useState(location.hash || '#/');
  useEffect(() => {
    const onChange = () => setHash(location.hash || '#/');
    window.addEventListener('hashchange', onChange);
    return () => window.removeEventListener('hashchange', onChange);
  }, []);
  return hash;
}

function applyTheme(pref) {
  const resolved =
    pref === 'auto'
      ? window.matchMedia('(prefers-color-scheme: dark)').matches
        ? 'dark'
        : 'light'
      : pref;
  document.documentElement.setAttribute('data-theme', resolved);
  window.dispatchEvent(new Event('themechange'));
}

function App() {
  const hash = useHashRoute();
  const [auth, setAuth] = useState(null); // null=checking, else {auth_required, logged_in}
  const [theme, setThemeState] = useState(localStorage.getItem('fintrack-theme') || 'auto');

  const [owners, setOwners] = useState(null); // null=loading
  const [ownerId, setOwnerId] = useState(Number(localStorage.getItem('fintrack-owner')) || null);

  const setOwner = (o) => {
    if (o) localStorage.setItem('fintrack-owner', o.id);
    else localStorage.removeItem('fintrack-owner');
    setOwnerId(o ? o.id : null);
  };
  const loadOwners = () =>
    api.get('api/owners').then(setOwners).catch(() => setOwners((prev) => prev || []));

  const setTheme = (pref) => {
    localStorage.setItem('fintrack-theme', pref);
    setThemeState(pref);
    applyTheme(pref);
  };

  useEffect(() => {
    applyTheme(theme);
    const mq = window.matchMedia('(prefers-color-scheme: dark)');
    const onMq = () => theme === 'auto' && applyTheme('auto');
    mq.addEventListener('change', onMq);
    return () => mq.removeEventListener('change', onMq);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [theme]);

  useEffect(() => {
    api.get('api/auth/status').then(setAuth).catch(() => setAuth({ auth_required: false, logged_in: true }));
    return onUnauthorized(() => setAuth({ auth_required: true, logged_in: false }));
  }, []);

  const loggedIn = auth?.logged_in;
  // Reload on navigation too, so people added on another device show up.
  useEffect(() => {
    if (loggedIn) loadOwners();
  }, [loggedIn, hash]);

  const logout = async () => {
    await api.post('api/auth/logout', {});
    setAuth({ auth_required: true, logged_in: false });
  };

  if (auth === null) return null;
  if (auth.auth_required && !auth.logged_in) {
    return <Login onSuccess={() => setAuth({ auth_required: true, logged_in: true })} />;
  }

  // Wait for the list, so a remembered person never flashes the family totals.
  if (owners === null) return null;
  const owner = owners.find((o) => o.id === ownerId) || null;

  let view;
  const etfMatch = hash.match(/^#\/etf\/(\d+)/);
  if (etfMatch) view = <EtfDetail id={etfMatch[1]} owner={owner} owners={owners} />;
  else if (hash.startsWith('#/allocation')) view = <Allocation owner={owner} />;
  else if (hash.startsWith('#/compare')) view = <Compare />;
  else if (hash.startsWith('#/settings'))
    view = (
      <Settings
        theme={theme}
        setTheme={setTheme}
        authRequired={auth.auth_required}
        onLogout={logout}
        owner={owner}
        owners={owners}
        onOwnersChange={loadOwners}
      />
    );
  else view = <Dashboard owner={owner} owners={owners} setOwner={setOwner} />;

  return (
    <div class="shell">
      <header class="topbar">
        <h1>
          <a href="#/" style="color:inherit">
            Fintrack
          </a>
        </h1>
        {owners.length > 0 && <OwnerSwitch owners={owners} value={owner} onChange={setOwner} />}
      </header>
      {/* Remount per person: late responses can never fill another person's view. */}
      <Fragment key={owner ? owner.id : 'all'}>{view}</Fragment>
      <nav class="nav">
        {NAV.map((n) => (
          <a
            key={n.hash}
            href={n.hash}
            class={
              (n.hash === '#/' ? hash === '#/' || hash === '' || etfMatch : hash.startsWith(n.hash))
                ? 'active'
                : ''
            }
          >
            <span class="ico">{n.ico}</span>
            {n.label}
          </a>
        ))}
      </nav>
    </div>
  );
}

render(<App />, document.getElementById('app'));

// PWA: register the service worker with a relative path (sub-path safe).
if ('serviceWorker' in navigator && !import.meta.env.DEV) {
  navigator.serviceWorker.register('./sw.js').catch(() => {});
}
