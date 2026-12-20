/**
 * IncomeExpenseChart.jsx — Income vs expenses per month, side by side.
 *
 * data: [{ label: 'Jul', income, expense }]  (oldest → newest)
 * The difference between each pair of bars is what was left that month.
 */

import { fmt } from '../utils/format.js';

const INCOME_COLOR  = '#34d399';
const EXPENSE_COLOR = '#818cf8';

export default function IncomeExpenseChart({ data }) {
  const max = Math.max(1, ...data.flatMap(d => [d.income, d.expense])) * 1.08;

  return (
    <div>
      <div className="ie-chart" role="img"
           aria-label={`Ingresos y gastos de los últimos ${data.length} meses`}>
        {data.map(d => {
          const left = d.income - d.expense;
          return (
            <div key={d.label} className="ie-col" title={`${d.label}: entraron ${fmt(d.income)}, salieron ${fmt(d.expense)}`}>
              <div className="ie-bars">
                <div className="ie-bar" style={{ height: `${(d.income / max) * 100}%`, background: INCOME_COLOR }} />
                <div className="ie-bar" style={{ height: `${(d.expense / max) * 100}%`, background: EXPENSE_COLOR }} />
              </div>
              <div className="ie-label">{d.label}</div>
              <div className="ie-net mono" style={{ color: left >= 0 ? 'var(--green)' : 'var(--red)' }}>
                {d.income || d.expense ? fmt(left, { compact: true, sign: true }) : '—'}
              </div>
            </div>
          );
        })}
      </div>
      <div style={{ display: 'flex', gap: 16, fontSize: 12, color: 'var(--text-dim)', marginTop: 10 }}>
        <Legend color={INCOME_COLOR} label="Ingresos" />
        <Legend color={EXPENSE_COLOR} label="Gastos" />
        <span style={{ color: 'var(--text-mute)' }}>· Debajo: lo que te quedó</span>
      </div>
    </div>
  );
}

function Legend({ color, label }) {
  return (
    <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
      <span style={{ width: 9, height: 9, borderRadius: 2, background: color }} /> {label}
    </span>
  );
}
