/**
 * GettingStarted.jsx — First-steps checklist on the home page for new people.
 *
 * Each step checks itself from real data (no manual ticking), so it disappears
 * once the account is set up — or earlier if the person hides it.
 */

import { useNavigate } from 'react-router-dom';
import { Check, ChevronRight, X } from 'lucide-react';

import { useAppContext } from '../context/AppContext.jsx';
import { useAuth } from '../context/authContext.js';
import { markTutorialSeen } from '../api/client.js';

const DISMISS_KEY = 'guide-dismissed';

export default function GettingStarted({ hasBudget }) {
  const { transactions, subscriptions, recurringExpenses, debts } = useAppContext();
  const { me, setMe } = useAuth();
  const navigate = useNavigate();
  const myId = me.user.id;

  const steps = [
    {
      done: transactions.some(t => t.type === 'income' && t.userId === myId),
      title: 'Registra tus ingresos',
      desc: 'Dinos cuánto ganas al mes para saber cuánto puedes gastar.',
      to: '/presupuesto',
    },
    {
      done: hasBudget,
      title: 'Define tu presupuesto',
      desc: 'Ponle un tope a cada categoría; te avisaremos cuando te acerques.',
      to: '/presupuesto',
    },
    {
      done: transactions.some(t => t.type === 'expense' && t.userId === myId && !t.subscriptionId && !t.debtId && !t.recurringExpenseId),
      title: 'Registra tus gastos',
      desc: 'Agrégalos con el botón “Nueva” o importa el extracto de tu tarjeta.',
      to: '/extractos',
    },
    {
      done: subscriptions.length + recurringExpenses.length + debts.length > 0,
      title: 'Agrega tus pagos fijos',
      desc: 'Suscripciones, créditos y gastos de cada mes se descuentan solos.',
      to: '/presupuesto',
    },
    {
      done: me.members.length > 1,
      title: 'Invita a tu pareja o familia',
      desc: 'Opcional: vean juntos sus finanzas, cada quien decide qué comparte.',
      to: '/grupo',
    },
  ];

  const completed = steps.filter(s => s.done).length;
  if (completed === steps.length || me.tutorials_seen?.includes(DISMISS_KEY)) return null;

  const dismiss = async () => {
    // Hide right away; remember it on the account so it stays hidden on every device
    setMe(prev => ({ ...prev, tutorials_seen: [...(prev.tutorials_seen ?? []), DISMISS_KEY] }));
    try { await markTutorialSeen(DISMISS_KEY); } catch { /* hidden for this visit anyway */ }
  };

  return (
    <div className="card guide" style={{ marginBottom: 24 }}>
      <div className="card-head" style={{ alignItems: 'flex-start' }}>
        <div>
          <div style={{ fontSize: 16, fontWeight: 600 }}>Primeros pasos</div>
          <div style={{ fontSize: 13, color: 'var(--text-dim)', marginTop: 4 }}>
            Completa estos pasos para que la app pueda mostrarte cómo vas y hacia dónde vas.
          </div>
        </div>
        <button className="btn icon ghost" onClick={dismiss} aria-label="Ocultar primeros pasos" title="Ocultar">
          <X size={15} />
        </button>
      </div>

      <div className="bar" style={{ marginBottom: 14 }}>
        <div className="bar-fill" style={{ width: `${(completed / steps.length) * 100}%`, background: 'var(--green)' }} />
      </div>
      <div style={{ fontSize: 12, color: 'var(--text-mute)', marginBottom: 10 }}>{completed} de {steps.length} completados</div>

      <div className="guide-steps">
        {steps.map(step => (
          <button key={step.title} className={`guide-step${step.done ? ' done' : ''}`}
                  onClick={() => navigate(step.to)} disabled={step.done}>
            <span className="guide-check">{step.done && <Check size={13} />}</span>
            <span style={{ flex: 1, minWidth: 0 }}>
              <span className="guide-title">{step.title}</span>
              <span className="guide-desc">{step.desc}</span>
            </span>
            {!step.done && <ChevronRight size={16} style={{ color: 'var(--text-mute)', flexShrink: 0 }} />}
          </button>
        ))}
      </div>
    </div>
  );
}
