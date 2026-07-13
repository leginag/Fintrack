import { useEffect, useState } from 'preact/hooks';
import { api, fmtPct } from '../api.js';
import { ChartCanvas, RangeToggle } from '../components.jsx';
import { makeLineChart, lineDataset, shortDateLabels } from '../charts.js';

export function Compare() {
  const [etfs, setEtfs] = useState([]);
  const [base, setBase] = useState('');
  const [vs, setVs] = useState('SPYY.DE');
  const [range, setRange] = useState('1y');
  const [data, setData] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    api.get('api/etfs').then((rows) => {
      setEtfs(rows);
      if (rows.length) setBase(String(rows[0].id));
    }).catch((e) => setError(e.message));
  }, []);

  const run = async () => {
    if (!base || !vs.trim()) return;
    setBusy(true);
    setError('');
    try {
      setData(await api.get(`api/compare?base=${base}&vs=${encodeURIComponent(vs.trim())}&range=${range}`));
    } catch (e) {
      setError(e.message);
      setData(null);
    } finally {
      setBusy(false);
    }
  };

  // Re-run automatically when the range changes and we already have a result.
  useEffect(() => {
    if (data) run();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [range]);

  if (!etfs.length) return <div class="card empty">Add an ETF first, then compare it here.</div>;

  // Align the two series on the union of dates for the shared x-axis.
  let labels = [];
  let baseMap = new Map();
  let vsMap = new Map();
  if (data) {
    baseMap = new Map(data.base.series.map((p) => [p.date, p.pct]));
    vsMap = new Map(data.vs.series.map((p) => [p.date, p.pct]));
    labels = [...new Set([...baseMap.keys(), ...vsMap.keys()])].sort();
  }

  return (
    <div class="card">
      <h2>Benchmark comparison</h2>
      <div class="form-row">
        <label class="field">
          Your ETF
          <select value={base} onChange={(e) => setBase(e.target.value)}>
            {etfs.map((e) => (
              <option value={e.id}>{e.ticker}</option>
            ))}
          </select>
        </label>
        <label class="field">
          Compare against (any Yahoo ticker)
          <input
            type="text"
            value={vs}
            placeholder="e.g. SPYY.DE, IWDA.AS, ^GSPC"
            onInput={(e) => setVs(e.target.value)}
          />
        </label>
        <RangeToggle value={range} onChange={setRange} />
        <button class="primary" disabled={busy} onClick={run}>
          {busy ? 'Loading…' : 'Compare'}
        </button>
      </div>
      {error && <p class="error">{error}</p>}
      {data && labels.length > 1 && (
        <div style="margin-top:12px">
          <ChartCanvas
            deps={[data]}
            tall
            build={(canvas, tokens) =>
              makeLineChart(
                canvas,
                tokens,
                shortDateLabels(labels),
                [
                  lineDataset(tokens, {
                    label: data.base.ticker,
                    data: labels.map((d) => baseMap.get(d) ?? null),
                    color: tokens.series[0],
                  }),
                  lineDataset(tokens, {
                    label: data.vs.ticker,
                    data: labels.map((d) => vsMap.get(d) ?? null),
                    color: tokens.series[1],
                  }),
                ],
                { legend: true, yFmt: (v) => fmtPct(v) }
              )
            }
          />
          <p class="subtle">Both series indexed to 0 % at the start of the period.</p>
        </div>
      )}
    </div>
  );
}
