/**
 * Dashboard.jsx — Inicio: how your money has been, how it is, and where it's going.
 *
 *   Primeros pasos  checklist for new accounts (GettingStarted)
 *   Presente        this month: what's left, the KPIs, alerts, where the money went
 *   Pasado          last 6 months: income vs expenses, averages, categories that changed
 *   Futuro          "si sigues así": month-end projection, savings in 6/12 months,
 *                   when each debt will be paid off
 *
 * Data: transactions/subscriptions/debts from AppContext (already limited by the
 * backend to what this person can see) + /api/summary/budget for manual budgets.
 * The calculations live in utils/insights.js; the budget totals use the same
 * utils/autoBudget.js as the Presupuesto page so both always show the same numbers.
 */

import { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  AlertTriangle, ArrowDown, ArrowRight, ArrowUp, CalendarClock, CircleCheck, Clock, Plus, Tag, TrendingDown, TrendingUp,
} from 'lucide-react';

import { useAppContext } from '../context/AppContext.jsx';
import { useAuth } from '../context/authContext.js';
import { filterTxns } from '../data/seed.js';
import { getBudgetSummary } from '../api/client.js';
import { computeAutoBudgetExtras, extraForCategory } from '../utils/autoBudget.js';
import { fmt } from '../utils/format.js';
import {
  categoryShifts, debtPayoff, lastMonths, monthTotals, projectMonthEnd, shiftMonth,
} from '../utils/insights.js';
import DonutChart from '../components/DonutChart.jsx';
import GettingStarted from '../components/GettingStarted.jsx';
import IncomeExpenseChart from '../components/IncomeExpenseChart.jsx';
import MonthNav from '../components/MonthNav.jsx';
import UserToggle from '../components/UserToggle.jsx';

const MONTHS_SHORT = ['Ene','Feb','Mar','Abr','May','Jun','Jul','Ago','Sep','Oct','Nov','Dic'];
const MONTHS_LONG  = ['Enero','Febrero','Marzo','Abril','Mayo','Junio','Julio','Agosto','Septiembre','Octubre','Noviembre','Diciembre'];
const monthYear = (date) => `${MONTHS_LONG[date.getMonth()].toLowerCase()} de ${date.getFullYear()}`;

// "Ingresos" tracks income (never an expense budget); "Suscripciones" gets its
// budget from the subscriptions themselves (autoBudget) — both excluded here.
const EXCLUDED_FROM_BUDGET = new Set(['Ingresos', 'Suscripciones']);

export default function Dashboard({ openTxnForm }) {
  const {
    transactions, categories, subscriptions, recurringExpenses, debts, savings,
    users, userFilter, setUserFilter, isLoadingTxns,
  } = useAppContext();
  const { me } = useAuth();
  const navigate = useNavigate();

  const now = new Date();
  const [year,  setYear]  = useState(now.getFullYear());
  const [month, setMonth] = useState(now.getMonth() + 1);
  const isCurrentMonth = year === now.getFullYear() && month === now.getMonth() + 1;

  // ── Manual budget rows (planned per category) ──────────────────────────────
  const [budgetSummary, setBudgetSummary] = useState([]);
  useEffect(() => {
    getBudgetSummary(year, month, userFilter !== 'all' ? userFilter : null)
      .then(res => setBudgetSummary(res.categories || []))
      .catch(err => { console.error('Failed to load budget summary:', err); setBudgetSummary([]); });
  }, [year, month, userFilter]);

  // ── This month ─────────────────────────────────────────────────────────────
  const current = useMemo(
    () => monthTotals(transactions, userFilter, year, month, categories),
    [transactions, userFilter, year, month, categories],
  );
  const prevRef  = shiftMonth(year, month, -1);
  const previous = useMemo(
    () => monthTotals(transactions, userFilter, prevRef.year, prevRef.month, categories),
    [transactions, userFilter, prevRef.year, prevRef.month, categories],
  );
  const expenseDelta = previous.expense > 0 ? (current.expense - previous.expense) / previous.expense : null;

  const subsCatId = useMemo(() => categories.find(c => c.name === 'Suscripciones')?.id, [categories]);
  const autoBudget = useMemo(() => computeAutoBudgetExtras({
    subscriptions, recurringExpenses, debts, categories,
    userFilter, year, month, subsCategoryId: subsCatId,
  }), [subscriptions, recurringExpenses, debts, categories, userFilter, year, month, subsCatId]);

  const budgetVariable = budgetSummary
    .filter(c => !EXCLUDED_FROM_BUDGET.has(c.name))
    .reduce((s, c) => s + (c.planned || 0), 0);
  const budgetFixed = autoBudget.totalExtra;
  const budgetTotal = budgetVariable + budgetFixed;
  const hasBudget   = budgetTotal > 0;

  const daysInMonth = new Date(year, month, 0).getDate();
  const today       = isCurrentMonth ? now.getDate() : daysInMonth;
  const daysLeft    = Math.max(daysInMonth - today, 0);

  const catVsBudget = useMemo(() => budgetSummary
    .filter(c => !EXCLUDED_FROM_BUDGET.has(c.name))
    .map(c => {
      const catId = categories.find(cat => cat.name === c.name)?.id;
      const planned = (c.planned || 0) + (catId ? extraForCategory(autoBudget, catId) : 0);
      return { ...c, planned, pct: planned > 0 ? c.actual / planned : 0 };
    })
    .filter(c => c.planned > 0 || c.actual > 0)
    .sort((a, b) => b.pct - a.pct), [budgetSummary, categories, autoBudget]);

  const spendByCat = useMemo(() => {
    const map = {};
    filterTxns(transactions, userFilter, year, month).filter(t => t.type === 'expense').forEach(t => {
      const cat = categories.find(c => c.id === t.categoryId) ?? { name: 'Otra', color: '#94a3b8' };
      map[t.categoryId] ??= { value: 0, color: cat.color, label: cat.name };
      map[t.categoryId].value += t.amount;
    });
    const sorted = Object.values(map).sort((a, b) => b.value - a.value);
    const top = sorted.slice(0, 6);
    const rest = sorted.slice(6).reduce((s, c) => s + c.value, 0);
    return rest > 0 ? [...top, { value: rest, color: '#3b3b5b', label: 'Otras' }] : top;
  }, [transactions, userFilter, year, month, categories]);

  // ── Past: the 6 months up to the selected one ─────────────────────────────
  const history = useMemo(
    () => lastMonths(transactions, userFilter, year, month, 6, categories),
    [transactions, userFilter, year, month, categories],
  );
  // "Complete" months = before the current one, and with some activity
  const completeMonths = history.slice(0, isCurrentMonth ? -1 : undefined).filter(m => m.count > 0);
  const shifts = useMemo(
    () => categoryShifts(transactions, userFilter, year, month, categories).slice(0, 4),
    [transactions, userFilter, year, month, categories],
  );

  // ── Future ─────────────────────────────────────────────────────────────────
  const projectedExpense = projectMonthEnd(current, today, daysInMonth);
  const recent3 = completeMonths.slice(-3);
  // Monthly saved with own income (borrowed money / savings withdrawals aren't recurring)
  const avgNet = recent3.length ? recent3.reduce((s, m) => s + m.saved, 0) / recent3.length : null;
  const visibleDebts = debts.filter(d => d.status === 'active' && (userFilter === 'all' || !d.user_id || d.user_id === userFilter));
  const visibleSavings = savings.filter(p => userFilter === 'all' || !p.user_id || p.user_id === userFilter);

  if (isLoadingTxns) {
    return <div className="splash" style={{ minHeight: '60vh' }}>Cargando tus datos…</div>;
  }

  const viewName = userFilter === 'all'
    ? (users.length > 1 ? 'del grupo' : null)
    : (users.find(u => u.id === userFilter)?.id === me.user.id ? null : `de ${users.find(u => u.id === userFilter)?.name}`);

  return (
    <div>
      {/* ── Header ───────────────────────────────────────────────────────── */}
      <div className="topbar">
        <div>
          <h1 className="page-title">Hola, {me.user.name} 👋</h1>
          <div className="page-sub">
            {viewName ? `Así van las finanzas ${viewName}` : 'Así van tus finanzas'}
          </div>
        </div>
        <div style={{ display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap' }}>
          <UserToggle value={userFilter} onChange={setUserFilter} />
          <MonthNav year={year} month={month} onChange={(y, m) => { setYear(y); setMonth(m); }} />
          <button className="btn primary" onClick={() => openTxnForm()}>
            <Plus size={16} /> Nueva
          </button>
        </div>
      </div>

      <GettingStarted hasBudget={hasBudget} />

      {/* ══ PRESENTE ═════════════════════════════════════════════════════ */}
      <SectionHead
        eyebrow="Presente"
        title={isCurrentMonth ? `Así va ${MONTHS_LONG[month - 1].toLowerCase()}` : `Así cerró ${MONTHS_LONG[month - 1].toLowerCase()} ${year}`}
        desc={isCurrentMonth ? 'Lo que ha pasado este mes y cuánto te queda para lo que falta.' : 'El resumen de ese mes.'}
      />

      <div className="grid grid-12" style={{ marginBottom: 18 }}>
        <div className="col-8">
          <AvailableCard
            hasBudget={hasBudget} isCurrentMonth={isCurrentMonth} current={current}
            budgetTotal={budgetTotal} budgetFixed={budgetFixed} budgetVariable={budgetVariable}
            daysLeft={daysLeft} onCreateBudget={() => navigate('/presupuesto')}
          />
        </div>
        <div className="col-4">
          <AlertsCard catVsBudget={catVsBudget} isCurrentMonth={isCurrentMonth} />
        </div>
      </div>

      <div className="grid grid-4" style={{ marginBottom: 18 }}>
        <Kpi label="Entró" value={fmt(current.income, { compact: true })} color="var(--green)"
             foot={current.loans + current.withdrawals > 0
               ? `Incluye ${fmt(current.loans + current.withdrawals, { compact: true })} de préstamos o retiros de ahorro`
               : 'Ingresos del mes'} />
        <Kpi label="Salió" value={fmt(current.expense, { compact: true })}
             foot={expenseDelta === null ? 'Gastos del mes' : (
               <>
                 <span className={`pill ${expenseDelta > 0 ? 'down' : 'up'}`}>
                   {expenseDelta > 0 ? <ArrowUp size={10} /> : <ArrowDown size={10} />}
                   {Math.abs(Math.round(expenseDelta * 100))}%
                 </span>
                 vs {MONTHS_LONG[prevRef.month - 1].toLowerCase()}
               </>
             )} />
        <Kpi label="Te quedó" value={fmt(current.balance, { compact: true, sign: true })}
             color={current.balance >= 0 ? 'var(--green)' : 'var(--red)'} foot="Lo que entró menos lo que salió" />
        <Kpi label="Ahorro"
             value={current.savingsRate === null ? '—' : `${Math.round(current.savingsRate * 100)}%`}
             color="var(--accent)"
             foot={current.savingsRate === null
               ? 'Registra tus ingresos para calcularlo'
               : `De cada $100 que ganas, guardas $${Math.max(Math.round(current.savingsRate * 100), 0)}`} />
      </div>

      <div className="grid grid-12" style={{ marginBottom: 28 }}>
        <div className="col-6">
          <div className="card" style={{ height: '100%' }}>
            <div className="card-head"><div className="card-title">¿En qué se fue el dinero?</div></div>
            {spendByCat.length === 0 ? (
              <EmptyHint text="Aún no hay gastos este mes." action="Registrar un gasto" onAction={() => openTxnForm()} />
            ) : (
              <div className="donut-layout">
                <DonutChart data={spendByCat} centerLabel="Gastos" centerValue={fmt(current.expense, { compact: true })} />
                <div className="legend">
                  {spendByCat.map(d => (
                    <div key={d.label} className="legend-row">
                      <span className="cat-dot" style={{ background: d.color, width: 10, height: 10 }} />
                      <span className="name">{d.label}</span>
                      <span className="pct mono">{fmt(d.value, { compact: true })}</span>
                      <span className="mono" style={{ color: 'var(--text-mute)', fontSize: 12, minWidth: 34, textAlign: 'right' }}>
                        {current.expense > 0 ? Math.round((d.value / current.expense) * 100) : 0}%
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
        <div className="col-6">
          <div className="card" style={{ height: '100%' }}>
            <div className="card-head">
              <div className="card-title">Categorías vs presupuesto</div>
              <button className="card-action" onClick={() => navigate('/presupuesto')}>Ver presupuesto →</button>
            </div>
            {catVsBudget.length === 0 ? (
              <EmptyHint text="Define un presupuesto por categoría para ver aquí cómo vas en cada una."
                         action="Crear presupuesto" onAction={() => navigate('/presupuesto')} />
            ) : (
              <div style={{ display: 'grid', gap: 12 }}>
                {catVsBudget.slice(0, 6).map(c => (
                  <div key={c.name}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 5, fontSize: 13, gap: 8 }}>
                      <span>{c.icon} {c.name}</span>
                      <span className="mono" style={{ color: 'var(--text-dim)', fontSize: 12, whiteSpace: 'nowrap' }}>
                        <span style={{ color: c.pct > 1 ? 'var(--red)' : 'var(--text)' }}>{fmt(c.actual, { compact: true })}</span>
                        {' '}/ {fmt(c.planned, { compact: true })}
                      </span>
                    </div>
                    <div className="bar">
                      <div className="bar-fill" style={{
                        width: `${Math.min(c.pct * 100, 100)}%`,
                        background: c.pct > 1 ? 'var(--red)' : c.pct > 0.85 ? 'var(--amber)' : c.color,
                      }} />
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>

      {/* ══ PASADO ═══════════════════════════════════════════════════════ */}
      <SectionHead
        eyebrow="Pasado"
        title="Cómo te ha ido"
        desc="Tus últimos 6 meses: cuánto entró, cuánto salió y qué cambió."
      />

      <div className="grid grid-12" style={{ marginBottom: 18 }}>
        <div className="col-8">
          <div className="card" style={{ height: '100%' }}>
            <div className="card-head"><div className="card-title">Ingresos vs gastos</div></div>
            <IncomeExpenseChart data={history.map(m => ({ label: MONTHS_SHORT[m.month - 1], income: m.income, expense: m.expense }))} />
          </div>
        </div>
        <div className="col-4">
          <PastStats months={completeMonths} />
        </div>
      </div>

      <div className="card" style={{ marginBottom: 28 }}>
        <div className="card-head">
          <div className="card-title">Lo que más cambió</div>
          <span style={{ fontSize: 12, color: 'var(--text-mute)' }}>Promedio últimos 3 meses vs los 3 anteriores</span>
        </div>
        {shifts.length === 0 ? (
          <div style={{ fontSize: 13, color: 'var(--text-mute)' }}>
            Sin cambios importantes. Con más meses registrados verás aquí qué categorías suben o bajan.
          </div>
        ) : (
          <div className="shift-grid">
            {shifts.map(s => (
              <div key={s.id} className="shift-item">
                <span className="shift-icon" style={{ background: `${s.color}22` }}>{s.icon}</span>
                <div style={{ flex: 1, minWidth: 0 }}>
                  <div style={{ fontWeight: 500, fontSize: 14 }}>{s.name}</div>
                  <div style={{ fontSize: 12, color: 'var(--text-mute)' }}>
                    {fmt(s.before, { compact: true })} → {fmt(s.recent, { compact: true })} al mes
                  </div>
                </div>
                <span className={`pill ${s.delta > 0 ? 'down' : 'up'}`}>
                  {s.delta > 0 ? <TrendingUp size={11} /> : <TrendingDown size={11} />}
                  {s.pct === null ? 'nuevo' : `${Math.abs(Math.round(s.pct * 100))}%`}
                </span>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* ══ FUTURO ═══════════════════════════════════════════════════════ */}
      <SectionHead
        eyebrow="Futuro"
        title="Si sigues así"
        desc="Proyecciones con tu ritmo actual. No son promesas: cambian con cada decisión que tomes."
      />

      <div className="grid grid-3" style={{ marginBottom: 18 }}>
        {isCurrentMonth ? (
          <ProjectionCard
            label="Este mes terminarías gastando"
            value={fmt(projectedExpense, { compact: true })}
            foot={current.income > 0
              ? (current.income - projectedExpense >= 0
                ? `Te sobrarían ~${fmt(current.income - projectedExpense, { compact: true })} de lo que entró.`
                : `Te faltarían ~${fmt(projectedExpense - current.income, { compact: true })} frente a lo que entró.`)
              : hasBudget
                ? `${projectedExpense > budgetTotal ? 'Por encima' : 'Por debajo'} de tu presupuesto de ${fmt(budgetTotal, { compact: true })}.`
                : 'Al ritmo de gasto de estos días.'}
            tone={current.income > 0 && projectedExpense > current.income ? 'bad' : 'neutral'}
          />
        ) : (
          <ProjectionCard label="Ese mes cerraste con" value={fmt(current.balance, { compact: true, sign: true })}
                          foot="Vuelve al mes actual para ver proyecciones." tone={current.balance >= 0 ? 'good' : 'bad'} />
        )}
        {[6, 12].map(n => (
          <ProjectionCard
            key={n}
            label={`En ${n} meses habrías ${avgNet !== null && avgNet < 0 ? 'acumulado un déficit de' : 'ahorrado'}`}
            value={avgNet === null ? '—' : fmt(Math.abs(avgNet * n), { compact: true })}
            foot={avgNet === null
              ? 'Necesitamos al menos un mes completo registrado para proyectar.'
              : `Si cada mes ahorras lo de tu promedio reciente (${fmt(avgNet, { compact: true, sign: true })}), sin contar préstamos ni retiros.`}
            tone={avgNet === null ? 'neutral' : avgNet >= 0 ? 'good' : 'bad'}
          />
        ))}
      </div>

      <div className="grid grid-12">
        <div className="col-6">
          <SavingsOutlook products={visibleSavings} debts={visibleDebts} onManage={() => navigate('/presupuesto')} />
        </div>
        <div className="col-6">
          <DebtsOutlook debts={visibleDebts} onManage={() => navigate('/presupuesto')} />
        </div>
      </div>
    </div>
  );
}

// ── Building blocks ───────────────────────────────────────────────────────────

function SectionHead({ eyebrow, title, desc }) {
  return (
    <div className="section-head">
      <div className="section-eyebrow">{eyebrow}</div>
      <h2 className="section-title">{title}</h2>
      <div className="section-desc">{desc}</div>
    </div>
  );
}

function Kpi({ label, value, foot, color }) {
  return (
    <div className="card">
      <div className="kpi-label">{label}</div>
      <div className="kpi-value mono" style={color ? { color } : undefined}>{value}</div>
      <div className="kpi-foot">{foot}</div>
    </div>
  );
}

function EmptyHint({ text, action, onAction }) {
  return (
    <div style={{ padding: '18px 4px', textAlign: 'center' }}>
      <div style={{ fontSize: 13, color: 'var(--text-dim)', marginBottom: 12, lineHeight: 1.5 }}>{text}</div>
      {action && <button className="btn" onClick={onAction}>{action}</button>}
    </div>
  );
}

/** The headline: how much is left to spend this month, and per day. */
function AvailableCard({ hasBudget, isCurrentMonth, current, budgetTotal, budgetFixed, budgetVariable, daysLeft, onCreateBudget }) {
  if (!hasBudget) {
    return (
      <div className="card hero-card" style={{ height: '100%' }}>
        <div className="kpi-label">Te quedó este mes</div>
        <div className="hero-value mono" style={{ color: current.balance >= 0 ? 'var(--green)' : 'var(--red)' }}>
          {fmt(current.balance, { sign: true })}
        </div>
        <div style={{ fontSize: 13, color: 'var(--text-dim)', margin: '6px 0 16px', lineHeight: 1.5 }}>
          Con un presupuesto te diremos cuánto puedes gastar cada día sin pasarte.
        </div>
        <button className="btn primary" onClick={onCreateBudget}>Crear mi presupuesto <ArrowRight size={15} /></button>
      </div>
    );
  }

  const left = budgetTotal - current.expense;
  const variableLeft = Math.max(budgetVariable - current.variable, 0);
  const perDay = daysLeft > 0 ? variableLeft / daysLeft : 0;
  const pct = (spent, total) => (total > 0 ? Math.min((spent / total) * 100, 100) : 0);

  return (
    <div className="card hero-card" style={{ height: '100%' }}>
      <div className="kpi-label">{left >= 0 ? 'Te quedan del presupuesto' : 'Te pasaste del presupuesto por'}</div>
      <div className="hero-value mono" style={{ color: left >= 0 ? 'var(--text)' : 'var(--red)' }}>{fmt(Math.abs(left))}</div>
      <div style={{ fontSize: 13, color: 'var(--text-dim)', marginTop: 4 }}>
        {isCurrentMonth && daysLeft > 0 && left > 0
          ? <>≈ <strong className="mono" style={{ color: 'var(--text)' }}>{fmt(perDay)}</strong> por día para gastos variables durante los {daysLeft} días que faltan.</>
          : `Gastaste ${fmt(current.expense, { compact: true })} de ${fmt(budgetTotal, { compact: true })} presupuestados.`}
      </div>

      <div style={{ display: 'grid', gap: 12, marginTop: 18 }}>
        <BudgetBar label="🔒 Fijos" hint="suscripciones, cuotas y gastos fijos — ya contados" spent={current.fixed} total={budgetFixed} pct={pct(current.fixed, budgetFixed)} color="var(--amber)" />
        <BudgetBar label="📊 Variables" hint="el día a día, por categoría" spent={current.variable} total={budgetVariable} pct={pct(current.variable, budgetVariable)}
                   color={current.variable > budgetVariable ? 'var(--red)' : 'linear-gradient(90deg, #6366f1, #a78bfa)'} />
      </div>
    </div>
  );
}

function BudgetBar({ label, hint, spent, total, pct, color }) {
  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12, marginBottom: 5, gap: 8 }}>
        <span style={{ color: 'var(--text-dim)', fontWeight: 500 }}>
          {label} <span style={{ color: 'var(--text-mute)', fontWeight: 400 }}>({hint})</span>
        </span>
        <span className="mono" style={{ color: 'var(--text-dim)', whiteSpace: 'nowrap' }}>{fmt(spent, { compact: true })} / {fmt(total, { compact: true })}</span>
      </div>
      <div className="bar"><div className="bar-fill" style={{ width: `${pct}%`, background: color }} /></div>
    </div>
  );
}

/** Things that need attention: overspent categories, pending reviews, pending payments. */
function AlertsCard({ catVsBudget, isCurrentMonth }) {
  const { transactions, userFilter } = useAppContext();
  const navigate = useNavigate();

  const alerts = [];
  catVsBudget.filter(c => c.pct > 1).slice(0, 2).forEach(c => alerts.push({
    icon: <AlertTriangle size={15} />, tone: 'warn',
    text: <>Te pasaste en <strong>{c.name}</strong>: {fmt(c.actual, { compact: true })} de {fmt(c.planned, { compact: true })}.</>,
    to: '/presupuesto',
  }));
  if (isCurrentMonth) {
    catVsBudget.filter(c => c.pct > 0.85 && c.pct <= 1).slice(0, 1).forEach(c => alerts.push({
      icon: <Clock size={15} />, tone: 'proj',
      text: <>Casi llegas al tope de <strong>{c.name}</strong> ({Math.round(c.pct * 100)}%).</>,
      to: '/presupuesto',
    }));
  }
  const mine = userFilter === 'all' ? transactions : transactions.filter(t => t.userId === userFilter);
  const toReview = mine.filter(t => t.needsReview).length;
  if (toReview > 0) alerts.push({
    icon: <Tag size={15} />, tone: 'tip',
    text: <>{toReview} transacci{toReview === 1 ? 'ón importada' : 'ones importadas'} por categorizar.</>,
    to: '/extractos',
  });
  const unpaid = mine.filter(t => t.isPending && t.recurringExpenseId).length;
  if (isCurrentMonth && unpaid > 0) alerts.push({
    icon: <CalendarClock size={15} />, tone: 'proj',
    text: <>{unpaid} gasto{unpaid === 1 ? ' fijo' : 's fijos'} por marcar como pagado{unpaid === 1 ? '' : 's'}.</>,
    to: '/transacciones',
  });

  return (
    <div className="card" style={{ height: '100%' }}>
      <div className="card-head"><div className="card-title">Para tener en cuenta</div></div>
      {alerts.length === 0 ? (
        <div style={{ display: 'flex', gap: 10, alignItems: 'center', fontSize: 13, color: 'var(--text-dim)' }}>
          <CircleCheck size={18} style={{ color: 'var(--green)' }} /> Todo en orden por ahora.
        </div>
      ) : alerts.slice(0, 4).map((a, i) => (
        <button key={i} className="insight alert-item" onClick={() => navigate(a.to)}>
          <div className={`insight-icon ${a.tone}`}>{a.icon}</div>
          <div className="insight-body" style={{ color: 'var(--text)' }}>{a.text}</div>
        </button>
      ))}
    </div>
  );
}

function PastStats({ months }) {
  if (months.length === 0) {
    return (
      <div className="card" style={{ height: '100%' }}>
        <div className="card-head"><div className="card-title">Tus promedios</div></div>
        <div style={{ fontSize: 13, color: 'var(--text-mute)', lineHeight: 1.5 }}>
          Cuando completes tu primer mes verás aquí cuánto gastas y ahorras en promedio.
        </div>
      </div>
    );
  }
  const avg = (pick) => months.reduce((s, m) => s + pick(m), 0) / months.length;
  const best = months.reduce((a, b) => (b.saved > a.saved ? b : a));
  const rates = months.filter(m => m.savingsRate !== null);
  const avgRate = rates.length ? rates.reduce((s, m) => s + m.savingsRate, 0) / rates.length : null;

  return (
    <div className="card" style={{ height: '100%' }}>
      <div className="card-head"><div className="card-title">Tus promedios</div></div>
      <div style={{ display: 'grid', gap: 14 }}>
        <Stat label="Gastas al mes" value={fmt(avg(m => m.expense), { compact: true })} />
        <Stat label="Te entra al mes" value={fmt(avg(m => m.ownIncome), { compact: true })} hint="sin préstamos ni retiros" />
        <Stat label="Ahorras" value={avgRate === null ? '—' : `${Math.round(avgRate * 100)}%`} hint="de lo que ganas" />
        <Stat label="Tu mejor mes" value={`${MONTHS_LONG[best.month - 1]}`} hint={`guardaste ${fmt(best.saved, { compact: true })}`} />
      </div>
      <div style={{ fontSize: 11, color: 'var(--text-mute)', marginTop: 12 }}>
        Basado en {months.length} mes{months.length === 1 ? '' : 'es'} completo{months.length === 1 ? '' : 's'}.
      </div>
    </div>
  );
}

function Stat({ label, value, hint }) {
  return (
    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', gap: 8 }}>
      <span style={{ fontSize: 13, color: 'var(--text-dim)' }}>
        {label}{hint && <span style={{ display: 'block', fontSize: 11, color: 'var(--text-mute)' }}>{hint}</span>}
      </span>
      <span className="mono" style={{ fontWeight: 600, fontSize: 16 }}>{value}</span>
    </div>
  );
}

function ProjectionCard({ label, value, foot, tone }) {
  const color = tone === 'good' ? 'var(--green)' : tone === 'bad' ? 'var(--red)' : 'var(--text)';
  return (
    <div className="card">
      <div className="kpi-label">{label}</div>
      <div className="kpi-value mono" style={{ color }}>{value}</div>
      <div className="kpi-foot" style={{ display: 'block', lineHeight: 1.5 }}>{foot}</div>
    </div>
  );
}

/** Savings products: how much there is, what it earns, and what's coming (CDT maturities). */
function SavingsOutlook({ products, debts, onManage }) {
  if (products.length === 0) {
    return (
      <div className="card" style={{ height: '100%' }}>
        <div className="card-head"><div className="card-title">Tus ahorros</div></div>
        <div style={{ fontSize: 13, color: 'var(--text-dim)', lineHeight: 1.5, marginBottom: 14 }}>
          Registra tus CDT, fondos o bolsillos para ver cuánto gana tu dinero y cuánto tendrás más adelante.
        </div>
        <button className="btn" onClick={onManage}>Agregar un ahorro</button>
      </div>
    );
  }
  const total = products.reduce((s, p) => s + p.balance, 0);
  const monthly = products.reduce((s, p) => s + p.monthly_yield, 0);
  const in12 = products.reduce((s, p) => s + p.value_in_12m, 0);
  const todayIso = new Date().toISOString().slice(0, 10);
  const nextCdt = products
    .filter(p => p.type === 'cdt' && p.maturity_date && p.maturity_date >= todayIso)
    .sort((a, b) => a.maturity_date.localeCompare(b.maturity_date))[0];
  const owed = debts.reduce((s, d) => s + (d.pending_amount ?? 0), 0);

  return (
    <div className="card" style={{ height: '100%' }}>
      <div className="card-head">
        <div className="card-title">Tus ahorros</div>
        <button className="card-action" onClick={onManage}>Gestionar →</button>
      </div>
      <div style={{ fontSize: 14, lineHeight: 1.6 }}>
        Tienes <strong className="mono" style={{ color: 'var(--green)' }}>{fmt(total)}</strong> ahorrados
        {monthly > 0 && <>, que ganan ≈ <strong className="mono">{fmt(monthly)}</strong> al mes</>}.
        {in12 > total && <> En 12 meses serían ≈ <strong className="mono">{fmt(in12)}</strong> sin nuevos aportes.</>}
      </div>
      {nextCdt && (
        <div className="debt-line" style={{ marginTop: 12 }}>
          <span style={{ fontSize: 18 }}>🏦</span>
          <span style={{ flex: 1, minWidth: 0, fontSize: 13 }}>
            <strong>{nextCdt.name}</strong> vence en {monthYear(new Date(`${nextCdt.maturity_date}T12:00:00`))}
          </span>
          <span className="mono" style={{ fontSize: 13 }}>≈ {fmt(nextCdt.value_at_maturity, { compact: true })}</span>
        </div>
      )}
      {owed > 0 && (
        <div style={{ fontSize: 12, color: 'var(--text-mute)', marginTop: 12 }}>
          Ahorros menos deudas: <strong className="mono" style={{ color: total - owed >= 0 ? 'var(--green)' : 'var(--red)' }}>
            {fmt(total - owed, { sign: true })}</strong>
        </div>
      )}
    </div>
  );
}

function DebtsOutlook({ debts, onManage }) {
  if (debts.length === 0) {
    return (
      <div className="card" style={{ height: '100%' }}>
        <div className="card-head"><div className="card-title">Tus deudas</div></div>
        <div style={{ fontSize: 13, color: 'var(--text-dim)' }}>
          No tienes deudas activas registradas. Si tienes créditos o tarjetas, agrégalos en Presupuesto para saber cuándo terminarás de pagarlos.
        </div>
      </div>
    );
  }
  const rows = debts
    .map(d => ({ debt: d, payoff: debtPayoff(d) }))
    .sort((a, b) => (a.payoff.months ?? 9999) - (b.payoff.months ?? 9999));
  const finite = rows.filter(r => r.payoff.date);
  const lastDate = finite.length === rows.length && finite.length > 0
    ? finite.reduce((a, b) => (b.payoff.date > a.payoff.date ? b : a)).payoff.date
    : null;
  const totalPending = debts.reduce((s, d) => s + (d.pending_amount ?? 0), 0);

  return (
    <div className="card" style={{ height: '100%' }}>
      <div className="card-head">
        <div className="card-title">Tus deudas</div>
        <button className="card-action" onClick={onManage}>Gestionar →</button>
      </div>
      <div style={{ fontSize: 14, marginBottom: 14, lineHeight: 1.5 }}>
        Debes <strong className="mono">{fmt(totalPending)}</strong>.
        {lastDate && <> Pagando como hasta ahora, quedarás <strong>libre de deudas en {monthYear(lastDate)}</strong>.</>}
      </div>
      <div style={{ display: 'grid', gap: 10 }}>
        {rows.map(({ debt, payoff }) => (
          <div key={debt.id} className="debt-line">
            <span className="cat-dot" style={{ background: debt.color, width: 10, height: 10 }} />
            <span style={{ flex: 1, minWidth: 0 }}>
              <span style={{ fontWeight: 500 }}>{debt.name}</span>
              <span style={{ display: 'block', fontSize: 12, color: 'var(--text-mute)' }}>
                Pendiente {fmt(debt.pending_amount, { compact: true })}
              </span>
            </span>
            <span style={{ fontSize: 13, textAlign: 'right' }}>
              {payoff.date && payoff.months > 0 && <>Libre en <strong>{monthYear(payoff.date)}</strong><span style={{ display: 'block', fontSize: 11, color: 'var(--text-mute)' }}>{payoff.months} cuota{payoff.months === 1 ? '' : 's'}</span></>}
              {payoff.noPayment && <span style={{ color: 'var(--text-mute)' }}>Sin cuota definida</span>}
              {payoff.never && <span style={{ color: 'var(--red)' }}>La cuota no cubre los intereses</span>}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}
