/**
 * importFormat.js — Small formatting helpers shared by the "Extractos" pages.
 *
 * Kept in utils/ (not in a component file) so React Fast Refresh keeps working:
 * component files must only export components.
 */

const MONTHS_SHORT = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];
export const MONTHS_LONG = ['Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio', 'Julio', 'Agosto', 'Septiembre', 'Octubre', 'Noviembre', 'Diciembre'];

// "2026-11-07" → Date at noon (avoids timezone shifting the day)
const toDate = (iso) => new Date(`${iso.slice(0, 10)}T12:00:00`);

/** "2026-11-07" → "7 nov" */
export function fmtDay(iso) {
  if (!iso) return '';
  const d = toDate(iso);
  return `${d.getDate()} ${MONTHS_SHORT[d.getMonth()]}`;
}

/** "2026-11-07" → "7 nov 2026" */
export function fmtDayYear(iso) {
  if (!iso) return '';
  return `${fmtDay(iso)} ${toDate(iso).getFullYear()}`;
}

/** Period label: "8 oct – 8 nov 2026" */
export function fmtRange(from, to) {
  if (!from || !to) return '';
  const sameYear = from.slice(0, 4) === to.slice(0, 4);
  return `${sameYear ? fmtDay(from) : fmtDayYear(from)} – ${fmtDayYear(to)}`;
}

/** Whole months touched by a date range: [{ key: "2026-10", label: "Octubre", from, to }] */
export function monthsInRange(from, to) {
  const out = [];
  if (!from || !to) return out;
  let y = Number(from.slice(0, 4));
  let m = Number(from.slice(5, 7));
  const endKey = to.slice(0, 7);
  for (;;) {
    const key = `${y}-${String(m).padStart(2, '0')}`;
    const last = new Date(y, m, 0).getDate();
    out.push({ key, label: MONTHS_LONG[m - 1], from: `${key}-01`, to: `${key}-${String(last).padStart(2, '0')}` });
    if (key >= endKey) break;
    m += 1;
    if (m > 12) { m = 1; y += 1; }
  }
  return out;
}

/** Category + subcategory display info from the categories list in AppContext. */
export function categoryInfo(categories, categoryId, subcategoryId) {
  const cat = categories.find(c => c.id === categoryId);
  if (!cat) return { icon: '📦', color: '#94a3b8', label: 'Sin categoría' };
  const sub = subcategoryId ? (cat.subcategories || []).find(s => s.id === subcategoryId) : null;
  return {
    icon:  sub?.icon && sub.icon !== '📦' ? sub.icon : cat.icon,
    color: cat.color,
    label: sub ? `${cat.name} › ${sub.name}` : cat.name,
  };
}

/** Where a suggested category came from → badge text + style + explanation. */
export const SUGGESTION_SOURCES = {
  user_rule:    { label: 'Tu regla',   tone: 'rule',    hint: 'Así lo categorizaste antes' },
  similar_rule: { label: 'Similar',    tone: 'similar', hint: 'Parecido a un comercio que ya categorizaste' },
  ai_rule:      { label: 'IA',         tone: 'ai',      hint: 'Sugerido por la IA en una importación anterior' },
  ai:           { label: 'IA',         tone: 'ai',      hint: 'Sugerido por la IA' },
  subscription: { label: 'Suscripción', tone: 'similar', hint: 'Cobro de una suscripción registrada' },
  default:      { label: 'Sin sugerencia', tone: 'plain', hint: 'No sabemos qué es — asígnale una categoría' },
};

/** "JUAN VALDEZ  torre" → "JUAN VALDEZ TORRE" — used to group rows of the same merchant. */
export const merchantGroupKey = (raw) => (raw || '').toUpperCase().replace(/\s+/g, ' ').trim();
