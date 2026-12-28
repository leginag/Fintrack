// Relative URLs so the app works from any sub-path behind a reverse proxy.
const listeners = new Set();

export function onUnauthorized(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

async function request(path, options = {}) {
  const resp = await fetch(path, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
  });
  if (resp.status === 401) {
    listeners.forEach((fn) => fn());
    throw new ApiError('Login required', 401);
  }
  if (!resp.ok) {
    let detail = `${resp.status} ${resp.statusText}`;
    try {
      const body = await resp.json();
      if (body.detail) detail = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail);
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(detail, resp.status);
  }
  if (resp.status === 204) return null;
  return resp.json();
}

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

export const api = {
  get: (path) => request(path),
  post: (path, body) => request(path, { method: 'POST', body: JSON.stringify(body) }),
  put: (path, body) => request(path, { method: 'PUT', body: JSON.stringify(body) }),
  del: (path) => request(path, { method: 'DELETE' }),
};

/** Limit a portfolio path to one person's lots; no owner means everyone. */
export function forOwner(path, owner) {
  if (!owner) return path;
  return `${path}${path.includes('?') ? '&' : '?'}owner=${owner.id}`;
}

const eur = new Intl.NumberFormat('de-DE', { style: 'currency', currency: 'EUR' });
const eurPrecise = new Intl.NumberFormat('de-DE', {
  style: 'currency',
  currency: 'EUR',
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

export function fmtEur(v) {
  return v == null ? '—' : eur.format(v);
}
export function fmtPrice(v) {
  return v == null ? '—' : eurPrecise.format(v);
}
export function fmtPct(v) {
  return v == null ? '—' : `${v > 0 ? '+' : ''}${v.toFixed(2)} %`;
}
export function fmtSigned(v) {
  return v == null ? '—' : `${v > 0 ? '+' : ''}${eur.format(v)}`;
}
export function fmtDate(iso) {
  if (!iso) return '—';
  const d = new Date(iso);
  return d.toLocaleString('de-DE', { day: '2-digit', month: '2-digit', year: 'numeric' });
}
export function fmtDateTime(iso) {
  if (!iso) return '—';
  const d = new Date(iso);
  return d.toLocaleString('de-DE', {
    day: '2-digit',
    month: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  });
}
