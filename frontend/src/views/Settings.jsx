import { useEffect, useState } from 'preact/hooks';
import { api, fmtDateTime } from '../api.js';

export function Settings({ theme, setTheme, authRequired, onLogout }) {
  const [etfs, setEtfs] = useState([]);
  const [ticker, setTicker] = useState('');
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState(null); // {ok, text}
  const [status, setStatus] = useState(null);
  const [refreshing, setRefreshing] = useState(false);

  const load = () => {
    api.get('api/etfs').then(setEtfs).catch(() => {});
    api.get('api/admin/status').then(setStatus).catch(() => {});
  };
  useEffect(load, []);

  const addEtf = async (e) => {
    e.preventDefault();
    if (!ticker.trim()) return;
    setBusy(true);
    setMsg(null);
    try {
      const etf = await api.post('api/etfs', { ticker: ticker.trim() });
      setMsg({ ok: true, text: `Added ${etf.ticker}${etf.name ? ` — ${etf.name}` : ''}` });
      setTicker('');
      load();
    } catch (err) {
      setMsg({ ok: false, text: err.message });
    } finally {
      setBusy(false);
    }
  };

  const removeEtf = async (etf) => {
    if (!confirm(`Stop tracking ${etf.ticker}? Its lots and history are kept.`)) return;
    await api.del(`api/etfs/${etf.id}`);
    load();
  };

  const refresh = async (what) => {
    setRefreshing(true);
    try {
      await api.post('api/admin/refresh', { what });
      load();
    } finally {
      setRefreshing(false);
    }
  };

  return (
    <div>
      <div class="card">
        <h2>Tracked ETFs</h2>
        <form class="form-row" onSubmit={addEtf}>
          <label class="field">
            Yahoo Finance ticker
            <input
              type="text"
              value={ticker}
              placeholder="e.g. WEBN.DE or SPYI.DE"
              onInput={(e) => setTicker(e.target.value)}
            />
          </label>
          <button type="submit" class="primary" disabled={busy}>
            {busy ? 'Checking…' : 'Add ETF'}
          </button>
        </form>
        {msg && <p class={msg.ok ? 'ok' : 'error'}>{msg.text}</p>}
        <p class="subtle">
          European listings need the exchange suffix: .DE (Xetra), .AS (Amsterdam), .L (London).
        </p>
        {etfs.length > 0 && (
          <table>
            <tbody>
              {etfs.map((e) => (
                <tr key={e.id}>
                  <td>
                    <strong>{e.ticker}</strong>
                    <div class="subtle">{e.name}</div>
                  </td>
                  <td class="num">
                    <button class="danger-ghost" onClick={() => removeEtf(e)}>
                      Remove
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      <div class="card">
        <h2>Data refresh</h2>
        <div class="form-row">
          <button disabled={refreshing} onClick={() => refresh('quotes')}>
            Refresh prices
          </button>
          <button disabled={refreshing} onClick={() => refresh('holdings')}>
            Refresh holdings
          </button>
          <button class="primary" disabled={refreshing} onClick={() => refresh('all')}>
            {refreshing ? 'Refreshing…' : 'Refresh everything'}
          </button>
        </div>
        {status?.last_runs?.length > 0 && (
          <div style="overflow-x:auto; margin-top:10px">
            <table>
              <thead>
                <tr>
                  <th>Job</th>
                  <th>Status</th>
                  <th>Last run</th>
                  <th>Message</th>
                </tr>
              </thead>
              <tbody>
                {status.last_runs.map((r) => (
                  <tr key={r.job}>
                    <td>{r.job}</td>
                    <td class={r.status === 'ok' ? 'ok' : 'error'}>{r.status}</td>
                    <td>{fmtDateTime(r.finished_at || r.started_at)}</td>
                    <td class="subtle">{r.message}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <p class="subtle">
          Prices auto-update every couple of hours on trading days; holdings weekly. Geographic
          data for UCITS ETFs usually comes from the overrides file on the NAS volume:
          <code> data/overrides/holdings.json</code>.
        </p>
      </div>

      <div class="card">
        <h2>Appearance</h2>
        <div class="form-row">
          <label class="field">
            Theme
            <select value={theme} onChange={(e) => setTheme(e.target.value)}>
              <option value="auto">Follow device</option>
              <option value="light">Light</option>
              <option value="dark">Dark</option>
            </select>
          </label>
          {authRequired && (
            <button onClick={onLogout}>Log out</button>
          )}
        </div>
      </div>
    </div>
  );
}
