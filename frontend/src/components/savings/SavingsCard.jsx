/**
 * SavingsCard.jsx — One savings product: balance, rate, what it's earning,
 * CDT maturity progress, quick actions and the movement history.
 */

import { useState } from 'react';
import {
  ArrowDownToLine, ArrowUpFromLine, ChevronDown, ChevronRight, MoreHorizontal, Pencil, RefreshCw, Trash2, Archive,
} from 'lucide-react';

import { fmt } from '../../utils/format.js';
import { fmtDay, fmtDayYear } from '../../utils/importFormat.js';
import Avatar from '../Avatar.jsx';
import { SAVINGS_TYPES } from './savingsTypes.js';

const MOVEMENT_LABELS = {
  deposit:    { label: 'Ahorro',      icon: <ArrowDownToLine size={13} />, color: 'var(--green)', sign: '+' },
  withdrawal: { label: 'Retiro',      icon: <ArrowUpFromLine size={13} />, color: 'var(--red)',   sign: '−' },
  adjustment: { label: 'Rendimiento', icon: <RefreshCw size={13} />,       color: 'var(--accent)', sign: '' },
};

const daysBetween = (a, b) => Math.round((new Date(`${b}T12:00:00`) - new Date(`${a}T12:00:00`)) / 86_400_000);

export default function SavingsCard({ product, owner, onDeposit, onWithdraw, onUpdateBalance, onEdit, onClose, onDelete, onDeleteMovement }) {
  const [expanded, setExpanded] = useState(false);
  const [menu, setMenu] = useState(false);
  const type = SAVINGS_TYPES[product.type];
  const rate = product.annual_rate != null ? Number(product.annual_rate) : null;
  const todayIso = new Date().toISOString().slice(0, 10);

  // CDT: how far along its term it is
  let cdt = null;
  if (product.type === 'cdt' && product.maturity_date) {
    const total = Math.max(daysBetween(product.start_date, product.maturity_date), 1);
    const left = daysBetween(todayIso, product.maturity_date);
    cdt = { left, pct: Math.min(Math.max((total - left) / total, 0), 1) * 100, matured: left <= 0 };
  }

  return (
    <div className="card" style={{ borderLeft: `4px solid ${product.color || type.color}`, padding: 0, overflow: 'hidden' }}>
      <div style={{ padding: '18px 20px' }}>
        {/* Header */}
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 10 }}>
          <div style={{ display: 'flex', gap: 12, alignItems: 'center', minWidth: 0 }}>
            <span className="shift-icon" style={{ background: `${type.color}22` }}>{type.icon}</span>
            <div style={{ minWidth: 0 }}>
              <div style={{ fontWeight: 600, fontSize: 16 }}>{product.name}</div>
              <div style={{ fontSize: 12, color: 'var(--text-mute)' }}>
                {type.short}{product.institution && ` · ${product.institution}`}
              </div>
            </div>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
            {owner ? <Avatar user={owner} /> : <span className="badge plain">Grupo</span>}
            <div style={{ position: 'relative' }}>
              <button className="btn icon ghost" onClick={() => setMenu(m => !m)} aria-label={`Opciones de ${product.name}`} style={{ padding: 6 }}>
                <MoreHorizontal size={16} />
              </button>
              {menu && (
                <>
                  <div style={{ position: 'fixed', inset: 0, zIndex: 59 }} onClick={() => setMenu(false)} />
                  <div className="menu-pop" style={{ position: 'absolute', right: 0, top: 'calc(100% + 4px)' }}>
                    <button onClick={() => { setMenu(false); onEdit(); }}><Pencil size={15} /> Editar</button>
                    <button onClick={() => { setMenu(false); onClose(); }}><Archive size={15} /> Cerrar este ahorro</button>
                    <button onClick={() => { setMenu(false); onDelete(); }} style={{ color: 'var(--red)' }}><Trash2 size={15} /> Eliminar</button>
                  </div>
                </>
              )}
            </div>
          </div>
        </div>

        {/* Balance */}
        <div style={{ marginTop: 14 }}>
          <div className="kpi-label">Saldo</div>
          <div className="mono" style={{ fontSize: 26, fontWeight: 600, letterSpacing: '-0.02em' }}>{fmt(product.balance)}</div>
          <div style={{ fontSize: 13, color: 'var(--text-dim)', marginTop: 2 }}>
            {rate
              ? <>{rate.toLocaleString('es-CO')}% EA · gana ≈ <strong className="mono" style={{ color: 'var(--green)' }}>{fmt(product.monthly_yield)}</strong> al mes</>
              : 'Sin rendimiento configurado'}
          </div>
        </div>

        {/* CDT term / projection */}
        {cdt ? (
          <div style={{ marginTop: 14 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12, color: 'var(--text-dim)', marginBottom: 5, gap: 8 }}>
              <span>{cdt.matured ? `Venció el ${fmtDayYear(product.maturity_date)}` : `Vence el ${fmtDayYear(product.maturity_date)}`}</span>
              {!cdt.matured && <span>faltan {cdt.left} días</span>}
            </div>
            <div className="bar"><div className="bar-fill" style={{ width: `${cdt.pct}%`, background: type.color }} /></div>
            <div style={{ fontSize: 12, color: 'var(--text-mute)', marginTop: 6 }}>
              {cdt.matured
                ? 'Actualiza el saldo con lo que te pagó el banco, o retíralo si ya no lo vas a renovar.'
                : <>Al vencimiento recibirías ≈ <strong className="mono" style={{ color: 'var(--text)' }}>{fmt(product.value_at_maturity)}</strong></>}
            </div>
          </div>
        ) : rate ? (
          <div style={{ fontSize: 12, color: 'var(--text-mute)', marginTop: 10 }}>
            En 12 meses tendrías ≈ <strong className="mono" style={{ color: 'var(--text)' }}>{fmt(product.value_in_12m)}</strong> sin hacer nuevos aportes.
          </div>
        ) : null}

        {product.total_yield !== 0 && (
          <div style={{ fontSize: 12, marginTop: 8, color: product.total_yield > 0 ? 'var(--green)' : 'var(--red)' }}>
            {product.total_yield > 0 ? 'Ha ganado' : 'Ha perdido'} {fmt(Math.abs(product.total_yield))} desde que lo registraste
          </div>
        )}

        {/* Actions */}
        <div style={{ display: 'flex', gap: 8, marginTop: 16, flexWrap: 'wrap' }}>
          <button className="btn sm primary" onClick={onDeposit}><ArrowDownToLine size={13} /> Ahorrar</button>
          <button className="btn sm" onClick={onWithdraw} disabled={product.balance <= 0}><ArrowUpFromLine size={13} /> Retirar</button>
          <button className="btn sm ghost" onClick={onUpdateBalance} title="Ajusta el saldo al valor que muestra tu banco">
            <RefreshCw size={13} /> Actualizar saldo
          </button>
        </div>
      </div>

      {/* History */}
      <button className="savings-history-toggle" onClick={() => setExpanded(e => !e)}>
        {expanded ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
        Movimientos ({product.savings_movements.length})
      </button>
      {expanded && (
        <div style={{ padding: '4px 20px 14px' }}>
          {product.savings_movements.length === 0 ? (
            <div style={{ fontSize: 13, color: 'var(--text-mute)', padding: '6px 0' }}>
              Aún no hay movimientos. Empezó con {fmt(product.opening_balance)}.
            </div>
          ) : product.savings_movements.map(m => {
            const meta = MOVEMENT_LABELS[m.type];
            return (
              <div key={m.id} className="savings-move">
                <span style={{ color: meta.color, display: 'flex' }}>{meta.icon}</span>
                <span style={{ flex: 1, minWidth: 0 }}>
                  <span style={{ fontSize: 13 }}>{meta.label}</span>
                  <span style={{ display: 'block', fontSize: 11, color: 'var(--text-mute)' }}>
                    {fmtDay(m.date)}{m.notes && ` · ${m.notes}`}{m.transaction_id && ' · en tus movimientos'}
                  </span>
                </span>
                <span className="mono" style={{ fontSize: 13, color: meta.color }}>
                  {m.type === 'adjustment' ? fmt(m.amount, { sign: true }) : `${meta.sign}${fmt(m.amount)}`}
                </span>
                <button className="btn icon ghost" onClick={() => onDeleteMovement(m)} aria-label="Eliminar movimiento" style={{ padding: 4 }}>
                  <Trash2 size={13} />
                </button>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
