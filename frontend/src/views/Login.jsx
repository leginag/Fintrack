import { useState } from 'preact/hooks';
import { api } from '../api.js';

export function Login({ onSuccess }) {
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError('');
    try {
      const res = await api.post('api/auth/login', { password });
      if (res.logged_in) onSuccess();
      else setError('Wrong password');
    } catch (err) {
      setError(err.status === 401 ? 'Wrong password' : err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div class="login-box card">
      <h2>Fintrack</h2>
      <p class="subtle">Enter the family password</p>
      <form onSubmit={submit}>
        <input
          type="password"
          value={password}
          autofocus
          onInput={(e) => setPassword(e.target.value)}
        />
        <button type="submit" class="primary" disabled={busy || !password}>
          {busy ? '…' : 'Unlock'}
        </button>
      </form>
      {error && <p class="error">{error}</p>}
    </div>
  );
}
