// Chart.js setup: minimal registration, theme tokens from CSS custom properties.
import {
  Chart,
  LineController,
  DoughnutController,
  LineElement,
  PointElement,
  ArcElement,
  CategoryScale,
  LinearScale,
  Tooltip,
  Legend,
  Filler,
} from 'chart.js';

Chart.register(
  LineController,
  DoughnutController,
  LineElement,
  PointElement,
  ArcElement,
  CategoryScale,
  LinearScale,
  Tooltip,
  Legend,
  Filler
);

export function themeTokens() {
  const css = getComputedStyle(document.documentElement);
  const t = (name) => css.getPropertyValue(name).trim();
  return {
    surface: t('--surface-1'),
    textSecondary: t('--text-secondary'),
    textMuted: t('--text-muted'),
    gridline: t('--gridline'),
    series: [1, 2, 3, 4, 5, 6, 7, 8].map((i) => t(`--series-${i}`)),
    seq: t('--seq'),
  };
}

function withAlpha(hex, alpha) {
  const n = parseInt(hex.slice(1), 16);
  const r = (n >> 16) & 255;
  const g = (n >> 8) & 255;
  const b = n & 255;
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}

export function baseOptions(tokens) {
  return {
    responsive: true,
    maintainAspectRatio: false,
    animation: false,
    interaction: { mode: 'index', intersect: false },
    plugins: {
      legend: { display: false },
      tooltip: {
        backgroundColor: tokens.surface,
        titleColor: tokens.textSecondary,
        bodyColor: tokens.textSecondary,
        borderColor: tokens.gridline,
        borderWidth: 1,
        padding: 10,
        boxPadding: 4,
        usePointStyle: true,
      },
    },
    scales: {
      x: {
        grid: { display: false },
        border: { color: tokens.gridline },
        ticks: {
          color: tokens.textMuted,
          maxTicksLimit: 6,
          maxRotation: 0,
          autoSkip: true,
        },
      },
      y: {
        grid: { color: tokens.gridline, drawTicks: false },
        border: { display: false },
        ticks: { color: tokens.textMuted, maxTicksLimit: 6, padding: 6 },
      },
    },
  };
}

export function lineDataset(tokens, { label, data, color, area = false, dashed = false }) {
  return {
    label,
    data,
    borderColor: color,
    backgroundColor: area ? withAlpha(color, 0.1) : color,
    fill: area,
    borderWidth: 2,
    borderDash: dashed ? [5, 4] : undefined,
    pointRadius: 0,
    pointHoverRadius: 5,
    pointHoverBackgroundColor: color,
    pointHoverBorderColor: tokens.surface,
    pointHoverBorderWidth: 2,
    tension: 0.1,
  };
}

export function shortDateLabels(dates) {
  return dates.map((d) => {
    const dt = new Date(d + 'T00:00:00');
    return dt.toLocaleDateString('de-DE', { month: 'short', year: '2-digit' });
  });
}

// Deduplicate consecutive identical tick labels (e.g. many points per month).
export function dateTickCallback(labels) {
  return function (value, index) {
    const label = labels[index];
    if (index > 0 && labels[index - 1] === label) return '';
    return label;
  };
}

export function makeLineChart(canvas, tokens, labels, datasets, { legend = false, yFmt } = {}) {
  const options = baseOptions(tokens);
  if (legend) {
    options.plugins.legend = {
      display: true,
      position: 'bottom',
      labels: { color: tokens.textSecondary, usePointStyle: true, pointStyle: 'line', boxHeight: 8 },
    };
  }
  if (yFmt) {
    options.scales.y.ticks.callback = (v) => yFmt(v);
  }
  return new Chart(canvas, { type: 'line', data: { labels, datasets }, options });
}

export function makeDonut(canvas, tokens, items, { valueFmt } = {}) {
  // Fixed slot order follows the item order handed in (stable per entity).
  return new Chart(canvas, {
    type: 'doughnut',
    data: {
      labels: items.map((i) => i.label),
      datasets: [
        {
          data: items.map((i) => i.value),
          backgroundColor: items.map((_, idx) => tokens.series[idx % tokens.series.length]),
          borderColor: tokens.surface,
          borderWidth: 2, // the 2px surface gap between segments
          hoverOffset: 6,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: false,
      cutout: '62%',
      plugins: {
        legend: {
          display: true,
          position: 'bottom',
          labels: { color: getComputedStyle(document.documentElement).getPropertyValue('--text-secondary').trim(), usePointStyle: true, boxHeight: 8 },
        },
        tooltip: {
          backgroundColor: tokens.surface,
          titleColor: tokens.textSecondary,
          bodyColor: tokens.textSecondary,
          borderColor: tokens.gridline,
          borderWidth: 1,
          padding: 10,
          callbacks: valueFmt
            ? { label: (ctx) => ` ${ctx.label}: ${valueFmt(ctx.parsed, ctx)}` }
            : undefined,
        },
      },
    },
  });
}
