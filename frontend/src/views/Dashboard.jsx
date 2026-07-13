import { useEffect, useState } from 'preact/hooks';
import { api, fmtEur, fmtPrice, fmtPct } from '../api.js';
import { ChartCanvas, StatTile, Delta, RangeToggle } from '../components.jsx';
import { makeLineChart, lineDataset, dateLabels } from '../charts.js';

export function Dashboard() {
  const [summary, setSummary] = useState(null);
  const [series, setSeries] = useState([]);
  const [range, setRange] = useState('1y');
  const [error, setError] = useState('');

  useEffect(() => {
    api.get('api/portfolio/summary').then(setSummary).catch((e) => setError(e.message));
  }, []);
  useEffect(() => {
    api.get(`api/portfolio/value?range=${range}`).then(setSeries).catch(() => setSeries([]));
  }, [range]);

  if (error) return <div class="card error">{error}</div>;
  if (!summary) return <div class="card empty">Loading…</div>;

  const total = summary.total;
  const hasEtfs = summary.etfs.length > 0;
  const latestAsOf = summary.etfs.map((e) => e.as_of).filter(Boolean).sort().at(-1);

  return (
    <div>
      <div class="card">
        <StatTile
          label="Family portfolio"
          value={total.value}
          delta={total.pnl}
          deltaPct={total.pnl_pct}
          asOf={latestAsOf}
        />
        {total.day_change != null && (
          <p style="margin:8px 0 0">
            <span class="subtle">Today: </span>
            <Delta value={total.day_change} pct={total.day_change_pct} />
          </p>
        )}
      </div>

      {series.length > 1 && (
        <div class="card">
          <div class="row-head">
            <h2>Portfolio value</h2>
            <RangeToggle value={range} onChange={setRange} />
          </div>
          <ChartCanvas
            deps={[series]}
            tall
            build={(canvas, tokens) =>
              makeLineChart(
                canvas,
                tokens,
                dateLabels(series.map((p) => p.date)),
                [
                  lineDataset(tokens, {
                    label: 'Value',
                    data: series.map((p) => p.value),
                    color: tokens.series[0],
                    area: true,
                  }),
                  lineDataset(tokens, {
                    label: 'Invested',
                    data: series.map((p) => p.cost),
                    color: tokens.textMuted,
                    dashed: true,
                  }),
                ],
                { legend: true, yFmt: (v) => fmtEur(v) }
              )
            }
          />
        </div>
      )}

      <div class="card">
        <h2>Holdings</h2>
        {!hasEtfs && (
          <div class="empty">
            No ETFs tracked yet — add your first one in <a href="#/settings">Settings</a>.
          </div>
        )}
        {hasEtfs && (
          <div style="overflow-x:auto">
            <table>
              <thead>
                <tr>
                  <th>ETF</th>
                  <th class="num">Price</th>
                  <th class="num">Day</th>
                  <th class="num">Value</th>
                  <th class="num">P&L</th>
                </tr>
              </thead>
              <tbody>
                {summary.etfs.map((e) => (
                  <tr
                    key={e.id}
                    class="clickable"
                    onClick={() => (location.hash = `#/etf/${e.id}`)}
                  >
                    <td>
                      <strong>{e.ticker}</strong>
                      <div class="subtle">{e.name}</div>
                    </td>
                    <td class="num">{fmtPrice(e.price)}</td>
                    <td class="num">
                      <Delta pct={e.day_change_pct} />
                    </td>
                    <td class="num">{fmtEur(e.value)}</td>
                    <td class="num">
                      <Delta value={e.pnl} pct={e.pnl_pct} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
