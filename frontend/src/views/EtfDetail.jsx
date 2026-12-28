import { useEffect, useState } from 'preact/hooks';
import { api, forOwner, fmtEur, fmtPrice, fmtDate } from '../api.js';
import { ChartCanvas, Delta, RangeToggle, WeightBars, AsOfBadge, StatTile } from '../components.jsx';
import { makeLineChart, lineDataset, dateLabels } from '../charts.js';

const EMPTY_LOT = { shares: '', purchase_price: '', purchase_date: '', note: '', owner_id: '' };

export function EtfDetail({ id, owner, owners }) {
  const [summary, setSummary] = useState(null);
  const [history, setHistory] = useState([]);
  const [holdings, setHoldings] = useState(null);
  const [range, setRange] = useState('1y');
  const [editing, setEditing] = useState(null); // null | {id?, ...fields}
  const [error, setError] = useState('');
  const [importMsg, setImportMsg] = useState(null); // {ok, text}

  const load = () => {
    api.get(forOwner('api/portfolio/summary', owner)).then(setSummary).catch((e) => setError(e.message));
  };
  const loadHistory = () => {
    api.get(`api/etfs/${id}/history?range=${range}`).then(setHistory).catch(() => setHistory([]));
  };
  useEffect(load, [id]);
  useEffect(loadHistory, [id, range]);

  const importCsv = async (e) => {
    const file = e.target.files?.[0];
    e.target.value = ''; // allow re-selecting the same file
    if (!file) return;
    setImportMsg(null);
    try {
      const text = await file.text();
      const res = await api.post(`api/etfs/${id}/history/import`, { csv: text });
      setImportMsg({
        ok: true,
        text: `Imported ${res.imported} days (${res.from} to ${res.to}).`,
      });
      loadHistory();
    } catch (err) {
      setImportMsg({ ok: false, text: err.message });
    }
  };
  useEffect(() => {
    api.get(`api/etfs/${id}/holdings`).then(setHoldings).catch(() => setHoldings(null));
  }, [id]);

  if (error) return <div class="card error">{error}</div>;
  if (!summary) return <div class="card empty">Loading…</div>;
  const etf = summary.etfs.find((e) => e.id === Number(id));
  if (!etf) return <div class="card empty">ETF not found.</div>;

  const showOwner = !owner && owners.length > 0;

  const saveLot = async (e) => {
    e.preventDefault();
    const body = {
      shares: Number(editing.shares),
      purchase_price: Number(editing.purchase_price),
      purchase_date: editing.purchase_date,
      note: editing.note || '',
    };
    if (owners.length > 0) body.owner_id = Number(editing.owner_id);
    try {
      if (editing.id) await api.put(`api/lots/${editing.id}`, body);
      else await api.post(`api/etfs/${id}/lots`, body);
      setEditing(null);
      load();
    } catch (err) {
      setError(err.message);
    }
  };

  const assignLot = async (lot, ownerId) => {
    try {
      await api.put(`api/lots/${lot.id}`, {
        shares: lot.shares,
        purchase_price: lot.purchase_price,
        purchase_date: lot.purchase_date,
        note: lot.note,
        owner_id: Number(ownerId),
      });
      load();
    } catch (err) {
      setError(err.message);
    }
  };

  const deleteLot = async (lotId) => {
    if (!confirm('Delete this lot?')) return;
    await api.del(`api/lots/${lotId}`);
    load();
  };

  return (
    <div>
      <div class="card">
        <div class="row-head">
          <div>
            <h2 style="margin:0">
              {etf.ticker} <span class="subtle">{etf.name}</span>
            </h2>
          </div>
          <Delta pct={etf.day_change_pct} />
        </div>
        <StatTile label="Current price" value={etf.price} asOf={etf.as_of} />
        {etf.value != null && (
          <p>
            {owner ? `${owner.name}'s position` : 'Position'}: <strong>{etf.shares}</strong> shares · value <strong>{fmtEur(etf.value)}</strong> ·
            P&L <Delta value={etf.pnl} pct={etf.pnl_pct} />
          </p>
        )}
      </div>

      <div class="card">
        <div class="row-head">
          <h2>Price history</h2>
          <RangeToggle value={range} onChange={setRange} />
        </div>
        {history.length > 1 ? (
          <ChartCanvas
            deps={[history]}
            tall
            build={(canvas, tokens) =>
              makeLineChart(
                canvas,
                tokens,
                dateLabels(history.map((p) => p.date)),
                [
                  lineDataset(tokens, {
                    label: etf.ticker,
                    data: history.map((p) => p.close),
                    color: tokens.series[0],
                    area: true,
                  }),
                ],
                { yFmt: (v) => fmtPrice(v) }
              )
            }
          />
        ) : (
          <div class="empty">No history for this range yet.</div>
        )}
        <div class="row-head" style="margin-top:10px">
          <span class="subtle">
            Missing history? Import the CSV from Yahoo's "Historical Data" download
            (also works with ariva.de / boerse-frankfurt exports).
          </span>
          <label class="btn" style="cursor:pointer">
            Import CSV
            <input
              type="file"
              accept=".csv,text/csv,text/plain"
              style="display:none"
              onChange={importCsv}
            />
          </label>
        </div>
        {importMsg && <p class={importMsg.ok ? 'ok' : 'error'}>{importMsg.text}</p>}
      </div>

      <div class="card">
        <div class="row-head">
          <h2>{owner && `${owner.name}: `}Purchase lots</h2>
          <button class="primary" onClick={() => setEditing({ ...EMPTY_LOT, owner_id: owner?.id ?? '' })}>
            Add lot
          </button>
        </div>
        {etf.lots.length === 0 && !editing && (
          <div class="empty">{owner ? `No lots for ${owner.name} yet.` : 'No lots yet — add your first purchase.'}</div>
        )}
        {etf.lots.length > 0 && (
          <div style="overflow-x:auto">
            <table>
              <thead>
                <tr>
                  <th>Date</th>
                  {showOwner && <th>Owner</th>}
                  <th class="num">Shares</th>
                  <th class="num">Buy price</th>
                  <th class="num">Cost</th>
                  <th class="num">Value</th>
                  <th class="num">P&L</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {etf.lots.map((lot) => (
                  <tr key={lot.id}>
                    <td>
                      {fmtDate(lot.purchase_date)}
                      {lot.note && <div class="subtle">{lot.note}</div>}
                    </td>
                    {showOwner && (
                      <td>
                        {lot.owner_name || (
                          <select
                            aria-label="Assign owner"
                            value=""
                            onChange={(e) => assignLot(lot, e.target.value)}
                          >
                            <option value="" disabled>
                              Assign…
                            </option>
                            {owners.map((o) => (
                              <option key={o.id} value={o.id}>
                                {o.name}
                              </option>
                            ))}
                          </select>
                        )}
                      </td>
                    )}
                    <td class="num">{lot.shares}</td>
                    <td class="num">{fmtPrice(lot.purchase_price)}</td>
                    <td class="num">{fmtEur(lot.cost)}</td>
                    <td class="num">{fmtEur(lot.value)}</td>
                    <td class="num">
                      <Delta value={lot.pnl} pct={lot.pnl_pct} />
                    </td>
                    <td class="num">
                      <button
                        onClick={() =>
                          setEditing({
                            id: lot.id,
                            shares: lot.shares,
                            purchase_price: lot.purchase_price,
                            purchase_date: lot.purchase_date,
                            note: lot.note,
                            owner_id: lot.owner_id ?? '',
                          })
                        }
                      >
                        Edit
                      </button>{' '}
                      <button class="danger-ghost" onClick={() => deleteLot(lot.id)}>
                        Delete
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {editing && (
          <form class="form-row" style="margin-top:12px" onSubmit={saveLot}>
            {owners.length > 0 && (
              <label class="field">
                Owner
                <select
                  required
                  value={editing.owner_id}
                  onChange={(e) => setEditing({ ...editing, owner_id: e.target.value })}
                >
                  <option value="" disabled>
                    Choose…
                  </option>
                  {owners.map((o) => (
                    <option key={o.id} value={o.id}>
                      {o.name}
                    </option>
                  ))}
                </select>
              </label>
            )}
            <label class="field">
              Shares
              <input
                type="number"
                step="any"
                min="0.000001"
                required
                value={editing.shares}
                onInput={(e) => setEditing({ ...editing, shares: e.target.value })}
              />
            </label>
            <label class="field">
              Buy price (EUR)
              <input
                type="number"
                step="any"
                min="0.000001"
                required
                value={editing.purchase_price}
                onInput={(e) => setEditing({ ...editing, purchase_price: e.target.value })}
              />
            </label>
            <label class="field">
              Purchase date
              <input
                type="date"
                required
                value={editing.purchase_date}
                onInput={(e) => setEditing({ ...editing, purchase_date: e.target.value })}
              />
            </label>
            <label class="field">
              Note
              <input
                type="text"
                value={editing.note}
                onInput={(e) => setEditing({ ...editing, note: e.target.value })}
              />
            </label>
            <button type="submit" class="primary">
              {editing.id ? 'Save' : 'Add'}
            </button>
            <button type="button" onClick={() => setEditing(null)}>
              Cancel
            </button>
          </form>
        )}
      </div>

      <div class="grid-2 grid-outer">
        <div class="card">
          <div class="row-head">
            <h2>Top holdings</h2>
            <AsOfBadge
              iso={holdings?.top_holdings?.[0]?.fetched_at}
              source={holdings?.top_holdings?.[0]?.source}
            />
          </div>
          {holdings?.top_holdings?.length ? (
            <WeightBars
              items={holdings.top_holdings.slice(0, 10).map((h) => ({
                label: h.name || h.symbol,
                title: h.symbol,
                weight: h.weight,
              }))}
            />
          ) : (
            <div class="empty">
              No holdings data yet. Yahoo has no data for some UCITS ETFs — add it via the
              overrides file (see Settings).
            </div>
          )}
        </div>
        <div class="card">
          <div class="row-head">
            <h2>Geographic distribution</h2>
            <AsOfBadge iso={holdings?.geo?.[0]?.fetched_at} source={holdings?.geo?.[0]?.source} />
          </div>
          {holdings?.geo?.length ? (
            <WeightBars
              items={holdings.geo.map((g) => ({ label: g.region, weight: g.weight }))}
            />
          ) : (
            <div class="empty">
              No geographic data. Yahoo rarely publishes it for UCITS ETFs — add it via the
              overrides file (see Settings).
            </div>
          )}
        </div>
      </div>

      {holdings?.sectors?.length > 0 && (
        <div class="card">
          <div class="row-head">
            <h2>Sectors</h2>
            <AsOfBadge iso={holdings.sectors[0].fetched_at} source={holdings.sectors[0].source} />
          </div>
          <WeightBars items={holdings.sectors.map((s) => ({ label: s.sector, weight: s.weight }))} />
        </div>
      )}
    </div>
  );
}
