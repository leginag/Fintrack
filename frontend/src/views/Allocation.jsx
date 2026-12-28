import { useEffect, useState } from 'preact/hooks';
import { api, forOwner, fmtEur } from '../api.js';
import { ChartCanvas, WeightBars } from '../components.jsx';
import { makeDonut } from '../charts.js';

export function Allocation({ owner }) {
  const [alloc, setAlloc] = useState(null);
  const [geo, setGeo] = useState([]);
  const [etfs, setEtfs] = useState([]);
  const [pair, setPair] = useState({ a: '', b: '' });
  const [overlap, setOverlap] = useState(null);
  const [error, setError] = useState('');

  useEffect(() => {
    api.get(forOwner('api/portfolio/allocation', owner)).then(setAlloc).catch((e) => setError(e.message));
    api.get(forOwner('api/portfolio/geo', owner)).then(setGeo).catch(() => setGeo([]));
    api.get('api/etfs').then((rows) => {
      setEtfs(rows);
      if (rows.length >= 2) setPair({ a: String(rows[0].id), b: String(rows[1].id) });
    }).catch(() => {});
  }, []);

  useEffect(() => {
    if (!pair.a || !pair.b || pair.a === pair.b) {
      setOverlap(null);
      return;
    }
    api
      .get(`api/portfolio/overlap?a=${pair.a}&b=${pair.b}`)
      .then(setOverlap)
      .catch(() => setOverlap(null));
  }, [pair.a, pair.b]);

  if (error) return <div class="card error">{error}</div>;
  if (!alloc) return <div class="card empty">Loading…</div>;
  if (!alloc.length)
    return (
      <div class="card empty">
        {owner
          ? `No purchases recorded for ${owner.name} yet.`
          : 'Add ETFs and lots first to see allocation.'}
      </div>
    );

  const tickerOf = (id) => etfs.find((e) => e.id === Number(id))?.ticker || '';

  return (
    <div>
      <div class="grid-2 grid-outer">
        <div class="card">
          <h2>{owner && `${owner.name}: `}Allocation by ETF</h2>
          <ChartCanvas
            deps={[alloc]}
            tall
            build={(canvas, tokens) =>
              makeDonut(
                canvas,
                tokens,
                alloc.map((a) => ({ label: a.ticker, value: a.value })),
                { valueFmt: (v, ctx) => `${fmtEur(v)} (${alloc[ctx.dataIndex].weight} %)` }
              )
            }
          />
        </div>
        <div class="card">
          <h2>{owner && `${owner.name}: `}Combined geographic exposure</h2>
          {geo.length ? (
            <WeightBars items={geo.map((g) => ({ label: g.region, weight: g.weight }))} />
          ) : (
            <div class="empty">
              No geographic data yet — it comes from the per-ETF overrides file.
            </div>
          )}
          <p class="subtle">Weighted by each ETF's share of the portfolio.</p>
        </div>
      </div>

      <div class="card">
        <h2>ETF overlap</h2>
        {etfs.length < 2 ? (
          <div class="empty">Track at least two ETFs to compare overlap.</div>
        ) : (
          <div>
            <div class="form-row">
              <label class="field">
                First ETF
                <select value={pair.a} onChange={(e) => setPair({ ...pair, a: e.target.value })}>
                  {etfs.map((e) => (
                    <option value={e.id}>{e.ticker}</option>
                  ))}
                </select>
              </label>
              <label class="field">
                Second ETF
                <select value={pair.b} onChange={(e) => setPair({ ...pair, b: e.target.value })}>
                  {etfs.map((e) => (
                    <option value={e.id}>{e.ticker}</option>
                  ))}
                </select>
              </label>
            </div>
            {pair.a === pair.b && <p class="subtle">Pick two different ETFs.</p>}
            {overlap && (
              <div style="margin-top:10px">
                <p>
                  Shared top holdings overlap:{' '}
                  <strong>{overlap.overlap_score.toFixed(1)} %</strong>{' '}
                  <span class="subtle">({overlap.note})</span>
                </p>
                {overlap.shared.length > 0 && (
                  <div style="overflow-x:auto">
                    <table>
                      <thead>
                        <tr>
                          <th>Holding</th>
                          <th class="num">{tickerOf(pair.a)}</th>
                          <th class="num">{tickerOf(pair.b)}</th>
                        </tr>
                      </thead>
                      <tbody>
                        {overlap.shared.map((s) => (
                          <tr key={s.symbol}>
                            <td>
                              {s.name || s.symbol} <span class="subtle">{s.symbol}</span>
                            </td>
                            <td class="num">{s.weight_a.toFixed(2)} %</td>
                            <td class="num">{s.weight_b.toFixed(2)} %</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
