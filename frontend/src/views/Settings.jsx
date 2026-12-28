import { useEffect, useState } from 'preact/hooks';
import { api, forOwner, fmtDateTime } from '../api.js';

function People({ owners, onChange }) {
  const [name, setName] = useState('');
  const [editing, setEditing] = useState(null); // null | {id, name}
  const [error, setError] = useState('');

  const run = async (action) => {
    setError('');
    try {
      await action();
      await onChange();
      return true;
    } catch (err) {
      setError(err.message);
      return false;
    }
  };
  const add = async (e) => {
    e.preventDefault();
    if (await run(() => api.post('api/owners', { name }))) setName('');
  };
  const rename = async (e) => {
    e.preventDefault();
    if (await run(() => api.put(`api/owners/${editing.id}`, { name: editing.name })))
      setEditing(null);
  };
  const remove = (o) => {
    if (confirm(`Remove ${o.name}?`)) run(() => api.del(`api/owners/${o.id}`));
  };

  return (
    <div class="card">
      <h2>People</h2>
      <form class="form-row" onSubmit={add}>
        <label class="field">
          Name
          <input
            type="text"
            required
            maxLength={40}
            value={name}
            onInput={(e) => setName(e.target.value)}
          />
        </label>
        <button type="submit" class="primary">
          Add person
        </button>
      </form>
      {error && <p class="error">{error}</p>}
      <p class="subtle">
        Each purchase belongs to one person. Switch between people at the top of the page. For
        shared investments, add a person called "Joint". Everyone who can open Fintrack sees
        all purchases.
      </p>
      {owners.length > 0 && (
        <table>
          <tbody>
            {owners.map((o) => (
              <tr key={o.id}>
                {editing?.id === o.id ? (
                  <td colSpan={2}>
                    <form class="form-row" onSubmit={rename}>
                      <input
                        type="text"
                        aria-label="New name"
                        required
                        maxLength={40}
                        value={editing.name}
                        onInput={(e) => setEditing({ ...editing, name: e.target.value })}
                      />
                      <button type="submit" class="primary">
                        Save
                      </button>
                      <button type="button" onClick={() => setEditing(null)}>
                        Cancel
                      </button>
                    </form>
                  </td>
                ) : (
                  <>
                    <td>
                      <strong>{o.name}</strong>
                    </td>
                    <td class="num">
                      <button onClick={() => setEditing({ id: o.id, name: o.name })}>Rename</button>{' '}
                      <button class="danger-ghost" onClick={() => remove(o)}>
                        Remove
                      </button>
                    </td>
                  </>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}

export function Settings({
  theme,
  setTheme,
  authRequired,
  onLogout,
  owner,
  owners,
  onOwnersChange,
}) {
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
    setMsg(null);
    try {
      await api.del(forOwner(`api/etfs/${etf.id}`, owner));
      load();
    } catch (err) {
      setMsg({ ok: false, text: `${etf.ticker} was not removed. ${err.message}` });
    }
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

      <People owners={owners} onChange={onOwnersChange} />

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
          Prices auto-update every couple of hours on trading days; holdings weekly.
        </p>
      </div>

      <div class="card">
        <h2>Geographic data (overrides file)</h2>
        <p class="subtle">
          Yahoo doesn't publish country weights for European UCITS ETFs, so Fintrack reads them
          from a file you edit on the NAS volume (the path below is inside the container —
          on the NAS it's in the mounted data folder, e.g.{' '}
          <code>/volume2/docker/fintrack/data/overrides/holdings.json</code>). Take the numbers
          from the ETF's factsheet on the issuer's website (Amundi, SSGA, iShares, …) — every
          factsheet has a country/region table. Weights are percentages. A starter file for
          WEBN/SPYI is created on first start. After editing, press "Refresh holdings" above.
        </p>
        {status?.overrides && (
          <table>
            <tbody>
              <tr>
                <td>File</td>
                <td style="text-align:right; word-break:break-all">
                  <code>{status.overrides.path}</code>
                </td>
              </tr>
              <tr>
                <td>Status</td>
                <td style="text-align:right; word-break:break-word">
                  {!status.overrides.exists ? (
                    <span class="error">not found</span>
                  ) : status.overrides.valid ? (
                    <span class="ok">loaded</span>
                  ) : (
                    <span class="error">invalid JSON: {status.overrides.error}</span>
                  )}
                </td>
              </tr>
              {status.overrides.tickers.length > 0 && (
                <tr>
                  <td style="white-space:nowrap">Overrides for</td>
                  <td style="text-align:right">{status.overrides.tickers.join(', ')}</td>
                </tr>
              )}
            </tbody>
          </table>
        )}
        <p class="subtle" style="margin-bottom:0">
          Format — any of <code>geo</code>, <code>top_holdings</code>, <code>sectors</code> per
          ticker; a section given here always wins over Yahoo data:
        </p>
        <pre style="overflow-x:auto; font-size:12px">{`{
  "WEBN.DE": {
    "geo": { "United States": 63.0, "Japan": 5.5, "Other": 31.5 },
    "top_holdings": [ { "symbol": "AAPL", "name": "Apple", "weight": 4.4 } ]
  }
}`}</pre>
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
