import { useEffect, useRef, useState } from 'preact/hooks';
import { fmtEur, fmtPct, fmtSigned, fmtDateTime } from './api.js';
import { themeTokens } from './charts.js';

/** Canvas wrapper that rebuilds its Chart.js instance on data/theme change. */
export function ChartCanvas({ build, deps, tall = false }) {
  const ref = useRef(null);
  const chartRef = useRef(null);
  const [themeTick, setThemeTick] = useState(0);

  useEffect(() => {
    const onTheme = () => setThemeTick((t) => t + 1);
    window.addEventListener('themechange', onTheme);
    return () => window.removeEventListener('themechange', onTheme);
  }, []);

  useEffect(() => {
    if (!ref.current) return;
    if (chartRef.current) chartRef.current.destroy();
    chartRef.current = build(ref.current, themeTokens());
    return () => {
      if (chartRef.current) {
        chartRef.current.destroy();
        chartRef.current = null;
      }
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, themeTick]);

  return (
    <div class={`chart-wrap${tall ? ' tall' : ''}`}>
      <canvas ref={ref} />
    </div>
  );
}

export function StatTile({ label, value, delta, deltaPct, asOf }) {
  const dir = delta == null ? null : delta >= 0 ? 'up' : 'down';
  return (
    <div>
      <div class="subtle">{label}</div>
      <div class="stat-row">
        <span class="stat-value">{fmtEur(value)}</span>
        {delta != null && (
          <span class={`delta ${dir}`}>
            {fmtSigned(delta)}
            {deltaPct != null && ` (${fmtPct(deltaPct)})`}
          </span>
        )}
      </div>
      {asOf && <div class="asof">as of {fmtDateTime(asOf)}</div>}
    </div>
  );
}

export function Delta({ value, pct }) {
  if (value == null && pct == null) return <span>—</span>;
  const v = value != null ? value : pct;
  const dir = v >= 0 ? 'up' : 'down';
  return (
    <span class={`delta ${dir}`}>
      {value != null ? fmtSigned(value) : fmtPct(pct)}
      {value != null && pct != null && ` (${fmtPct(pct)})`}
    </span>
  );
}

export function RangeToggle({ value, onChange, ranges = ['1w', '1m', '6m', '1y', 'max'] }) {
  return (
    <span class="range-toggle" role="group" aria-label="Time range">
      {ranges.map((r) => (
        <button key={r} class={r === value ? 'active' : ''} onClick={() => onChange(r)}>
          {r.toUpperCase()}
        </button>
      ))}
    </span>
  );
}

/** Whose lots the app is showing. value: owner object, or null for everyone. */
export function OwnerSwitch({ owners, value, onChange }) {
  return (
    <span class="range-toggle owner-switch" role="group" aria-label="Whose investments">
      {[null, ...owners].map((o) => {
        const active = (o?.id ?? null) === (value?.id ?? null);
        return (
          <button
            key={o?.id ?? 'all'}
            class={active ? 'active' : ''}
            aria-pressed={active}
            onClick={() => onChange(o)}
          >
            {o ? o.name : 'Everyone'}
          </button>
        );
      })}
    </span>
  );
}

/** Plain-HTML horizontal bars for holdings / geo weights (magnitude, one hue). */
export function WeightBars({ items, max }) {
  if (!items?.length) return null;
  const top = max || Math.max(...items.map((i) => i.weight));
  return (
    <div role="list">
      {items.map((i) => (
        <div class="hbar-row" role="listitem" key={i.label}>
          <span class="hbar-label" title={i.title || i.label}>
            {i.label}
          </span>
          <span class="hbar-track">
            <span class="hbar-fill" style={{ width: `${Math.max((i.weight / top) * 100, 1)}%` }} />
          </span>
          <span class="hbar-val">{i.weight.toFixed(1)} %</span>
        </div>
      ))}
    </div>
  );
}

export function AsOfBadge({ iso, source }) {
  if (!iso) return null;
  return (
    <span class="asof">
      {source ? `${source} · ` : ''}
      {fmtDateTime(iso)}
    </span>
  );
}
