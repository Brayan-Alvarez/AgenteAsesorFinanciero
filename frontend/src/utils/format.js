/**
 * format.js — Money formatting shared by every page.
 *
 *   fmt(2800000)                    → "$2.800.000"
 *   fmt(2800000, { compact: true }) → "$2.8M"
 *   fmt(45000,  { compact: true })  → "$45k"
 *   fmt(1200,   { sign: true })     → "+$1.200"
 */
export function fmt(n, { compact = false, sign = false } = {}) {
  if (n == null || isNaN(n)) return '$0';
  const abs = Math.abs(n);
  let s;
  if (compact && abs >= 1_000_000) s = `$${(n / 1_000_000).toFixed(1)}M`;
  else if (compact && abs >= 1_000) s = `$${Math.round(n / 1_000)}k`;
  else s = '$' + Math.round(n).toLocaleString('es-CO');
  if (sign && n > 0) s = '+' + s;
  return s;
}
