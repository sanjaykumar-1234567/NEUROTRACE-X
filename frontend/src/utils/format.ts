/**
 * Normalize a proportion (0..1) or percentage (0..100) safely into a 0..100 integer percentage.
 * Never multiplies by 100 twice.
 */
export function normalizeProportion(value: number | null | undefined): number | null {
  if (value === null || value === undefined || Number.isNaN(value)) return null;
  if (value > 1 && value <= 100) return value / 100;
  return Math.max(0, Math.min(1, value));
}

export function formatPercent(value: number | null | undefined, fallback = 'N/A'): string {
  const prop = normalizeProportion(value);
  if (prop === null) return fallback;
  return `${Math.round(prop * 100)}%`;
}
