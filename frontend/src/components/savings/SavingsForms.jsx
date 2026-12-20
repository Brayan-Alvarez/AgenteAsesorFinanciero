/**
 * SavingsForms.jsx — Forms for savings products (used inside <Modal>).
 *
 *   ProductForm   create / edit a CDT, fondo or bolsillo
 *   MovementForm  deposit or withdraw money
 *   BalanceForm   "actualizar saldo" to the value the bank shows today
 */

import { useState } from 'react';
import { LoaderCircle } from 'lucide-react';

import { errorMessage } from '../../api/client.js';
import { fmt } from '../../utils/format.js';
import Avatar from '../Avatar.jsx';
import { SAVINGS_TYPES } from './savingsTypes.js';

const today = () => new Date().toISOString().slice(0, 10);
const addMonths = (iso, months) => {
  const d = new Date(`${iso}T12:00:00`);
  d.setMonth(d.getMonth() + months);
  return d.toISOString().slice(0, 10);
};

// Shared submit handling: busy state + a clear message if saving fails
function useSubmit(onSave) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const submit = async (payload) => {
    setBusy(true);
    setError(null);
    try {
      await onSave(payload);
    } catch (err) {
      setError(errorMessage(err));
      setBusy(false);
    }
  };
  return { busy, error, submit };
}

function Actions({ busy, onCancel, label, disabled }) {
  return (
    <div style={{ display: 'flex', gap: 10, justifyContent: 'flex-end', marginTop: 18 }}>
      <button type="button" className="btn ghost" onClick={onCancel}>Cancelar</button>
      <button className="btn primary" disabled={busy || disabled}>
        {busy && <LoaderCircle size={14} className="spin" />} {label}
      </button>
    </div>
  );
}

function OwnerPicker({ users, value, onChange, allowGroup = true }) {
  return (
    <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
      {users.map(u => (
        <button key={u.id} type="button" className="btn" onClick={() => onChange(u.id)}
                style={{ flex: 1, justifyContent: 'center', borderColor: value === u.id ? u.color : 'var(--border)',
                         background: value === u.id ? 'var(--surface-2)' : 'var(--bg-2)' }}>
          <Avatar user={u} /> {u.name}
        </button>
      ))}
      {allowGroup && users.length > 1 && (
        <button type="button" className="btn" onClick={() => onChange('')}
                style={{ flex: 1, justifyContent: 'center', fontSize: 13, borderColor: !value ? 'var(--primary)' : 'var(--border)',
                         background: !value ? 'var(--surface-2)' : 'var(--bg-2)' }}>
          Todo el grupo
        </button>
      )}
    </div>
  );
}

// ── Create / edit product ─────────────────────────────────────────────────────

export function ProductForm({ initial, users, defaultUserId, onSave, onCancel }) {
  const isEdit = Boolean(initial);
  const [form, setForm] = useState(() => ({
    type:            initial?.type ?? 'pocket',
    name:            initial?.name ?? '',
    institution:     initial?.institution ?? '',
    user_id:         initial ? (initial.user_id ?? '') : (defaultUserId ?? users[0]?.id ?? ''),
    opening_balance: '',
    annual_rate:     initial?.annual_rate != null ? String(initial.annual_rate) : '',
    start_date:      initial?.start_date ?? today(),
    maturity_date:   initial?.maturity_date ?? '',
    notes:           initial?.notes ?? '',
  }));
  const set = (k, v) => setForm(f => ({ ...f, [k]: v }));
  const { busy, error, submit } = useSubmit(onSave);
  const isCdt = form.type === 'cdt';

  const handleSubmit = (e) => {
    e.preventDefault();
    const payload = {
      name:          form.name.trim(),
      institution:   form.institution.trim() || null,
      annual_rate:   form.annual_rate === '' ? null : Number(form.annual_rate),
      start_date:    form.start_date || null,
      maturity_date: isCdt ? (form.maturity_date || null) : null,
      notes:         form.notes.trim() || null,
    };
    if (!isEdit) {
      Object.assign(payload, {
        type: form.type,
        user_id: form.user_id || null,
        opening_balance: Number(form.opening_balance || 0),
        color: SAVINGS_TYPES[form.type].color,
      });
    }
    submit(payload);
  };

  return (
    <form onSubmit={handleSubmit}>
      {!isEdit && (
        <div className="field">
          <span className="field-label">¿Qué tipo de ahorro es?</span>
          <div style={{ display: 'grid', gap: 8 }}>
            {Object.entries(SAVINGS_TYPES).map(([key, t]) => (
              <button key={key} type="button" className={`option-card${form.type === key ? ' selected' : ''}`}
                      onClick={() => set('type', key)} style={{ marginBottom: 0, padding: 12 }}>
                <span className="option-icon" style={{ background: `${t.color}22`, fontSize: 18 }}>{t.icon}</span>
                <span>
                  <span className="option-title" style={{ fontSize: 14 }}>{t.label}</span>
                  <span className="option-desc">{t.description}</span>
                </span>
              </button>
            ))}
          </div>
        </div>
      )}

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: 12 }}>
        <div className="field">
          <label className="field-label" htmlFor="sv-name">Nombre</label>
          <input id="sv-name" className="input" required maxLength={60} value={form.name}
                 onChange={e => set('name', e.target.value)} placeholder={SAVINGS_TYPES[form.type].placeholder} />
        </div>
        <div className="field">
          <label className="field-label" htmlFor="sv-inst">
            Entidad <span style={{ color: 'var(--text-mute)', fontWeight: 400 }}>(opcional)</span>
          </label>
          <input id="sv-inst" className="input" maxLength={60} value={form.institution}
                 onChange={e => set('institution', e.target.value)} placeholder="Ej. Bancolombia, Nu, Davivienda" />
        </div>
      </div>

      {!isEdit && (
        <>
          <div className="field">
            <span className="field-label">¿De quién es?</span>
            <OwnerPicker users={users} value={form.user_id} onChange={v => set('user_id', v)} />
          </div>
          <div className="field">
            <label className="field-label" htmlFor="sv-balance">¿Cuánto tienes hoy en este ahorro?</label>
            <input id="sv-balance" className="input mono" type="number" min="0" value={form.opening_balance}
                   onChange={e => set('opening_balance', e.target.value)} placeholder="0" />
            <div className="field-hint">El monto actual, tal como aparece en tu banco. No se registra como gasto de este mes.</div>
          </div>
        </>
      )}

      <div className="field">
        <label className="field-label" htmlFor="sv-rate">
          Rendimiento <span style={{ color: 'var(--text-mute)', fontWeight: 400 }}>(% efectivo anual, opcional)</span>
        </label>
        <input id="sv-rate" className="input mono" type="number" min="0" max="100" step="0.01" value={form.annual_rate}
               onChange={e => set('annual_rate', e.target.value)} placeholder="Ej. 9.5" />
        <div className="field-hint">Lo encuentras como “tasa E.A.” en tu banco. Lo usamos para estimar cuánto gana tu dinero.</div>
      </div>

      {isCdt && (
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: 12 }}>
          <div className="field">
            <label className="field-label" htmlFor="sv-start">Fecha de apertura</label>
            <input id="sv-start" className="input" type="date" value={form.start_date}
                   onChange={e => set('start_date', e.target.value)} />
          </div>
          <div className="field">
            <label className="field-label" htmlFor="sv-maturity">Fecha de vencimiento</label>
            <input id="sv-maturity" className="input" type="date" value={form.maturity_date} min={form.start_date}
                   onChange={e => set('maturity_date', e.target.value)} />
            <div className="choice" style={{ marginTop: 6 }}>
              {[3, 6, 12].map(m => (
                <button key={m} type="button" onClick={() => set('maturity_date', addMonths(form.start_date || today(), m))}>
                  {m} meses
                </button>
              ))}
            </div>
          </div>
        </div>
      )}

      {error && <div className="callout error" style={{ marginTop: 6 }}>{error}</div>}
      <Actions busy={busy} onCancel={onCancel} label={isEdit ? 'Guardar cambios' : 'Agregar ahorro'} disabled={!form.name.trim()} />
    </form>
  );
}

// ── Deposit / withdraw ────────────────────────────────────────────────────────

export function MovementForm({ product, type, users, onSave, onCancel }) {
  const isDeposit = type === 'deposit';
  const [amount, setAmount] = useState('');
  const [date, setDate] = useState(today());
  const [userId, setUserId] = useState(product.user_id ?? users[0]?.id ?? '');
  const [record, setRecord] = useState(true);
  const [notes, setNotes] = useState('');
  const { busy, error, submit } = useSubmit(onSave);

  const value = Number(amount || 0);
  const newBalance = product.balance + (isDeposit ? value : -value);
  const tooMuch = !isDeposit && value > product.balance;

  return (
    <form onSubmit={e => {
      e.preventDefault();
      submit({ type, amount: value, date, user_id: userId || null, notes: notes.trim() || null, record_transaction: record });
    }}>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: 12 }}>
        <div className="field">
          <label className="field-label" htmlFor="mv-amount">{isDeposit ? '¿Cuánto vas a ahorrar?' : '¿Cuánto vas a retirar?'}</label>
          <input id="mv-amount" className="input mono" type="number" min="1" autoFocus required value={amount}
                 onChange={e => setAmount(e.target.value)} />
        </div>
        <div className="field">
          <label className="field-label" htmlFor="mv-date">Fecha</label>
          <input id="mv-date" className="input" type="date" required value={date} onChange={e => setDate(e.target.value)} />
        </div>
      </div>

      {users.length > 1 && (
        <div className="field">
          <span className="field-label">{isDeposit ? '¿Quién pone el dinero?' : '¿Quién lo recibe?'}</span>
          <OwnerPicker users={users} value={userId} onChange={setUserId} allowGroup={false} />
        </div>
      )}

      <label className="check-row">
        <input type="checkbox" checked={record} onChange={e => setRecord(e.target.checked)} />
        <span>
          <strong>Contarlo en mis movimientos del mes</strong>
          <span className="field-hint" style={{ display: 'block', marginTop: 2 }}>
            {isDeposit
              ? 'Se registra en “Ahorro e inversión”: cuenta como dinero ahorrado, no como gasto. Desmárcalo si el dinero ya estaba ahorrado en otra parte.'
              : 'Se registra como ingreso en “Retiros de ahorro” (no se toma como ingreso fijo en tus proyecciones). Desmárcalo si lo pasas a otro ahorro.'}
          </span>
        </span>
      </label>

      <div className="field" style={{ marginTop: 12 }}>
        <label className="field-label" htmlFor="mv-notes">Nota <span style={{ color: 'var(--text-mute)', fontWeight: 400 }}>(opcional)</span></label>
        <input id="mv-notes" className="input" value={notes} onChange={e => setNotes(e.target.value)} />
      </div>

      {value > 0 && (
        <div className={`callout${tooMuch ? ' error' : ''}`}>
          {tooMuch
            ? `Solo hay ${fmt(product.balance)} disponibles en este ahorro.`
            : <>Nuevo saldo de {product.name}: <strong className="mono">{fmt(newBalance)}</strong></>}
        </div>
      )}

      {error && <div className="callout error" style={{ marginTop: 10 }}>{error}</div>}
      <Actions busy={busy} onCancel={onCancel} label={isDeposit ? 'Ahorrar' : 'Retirar'} disabled={!value || tooMuch} />
    </form>
  );
}

// ── Update balance to the bank's value ────────────────────────────────────────

export function BalanceForm({ product, onSave, onCancel }) {
  const [balance, setBalance] = useState('');
  const [date, setDate] = useState(today());
  const { busy, error, submit } = useSubmit(onSave);
  const diff = balance === '' ? null : Number(balance) - product.balance;

  return (
    <form onSubmit={e => { e.preventDefault(); submit({ balance: Number(balance), date }); }}>
      <p style={{ fontSize: 13, color: 'var(--text-dim)', marginTop: 0, lineHeight: 1.5 }}>
        Escribe el saldo que muestra tu banco hoy. La diferencia con lo registrado ({fmt(product.balance)}) queda como
        rendimiento; no cuenta como ingreso ni como gasto del mes.
      </p>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: 12 }}>
        <div className="field">
          <label className="field-label" htmlFor="bal-amount">Saldo actual en el banco</label>
          <input id="bal-amount" className="input mono" type="number" min="0" autoFocus required value={balance}
                 onChange={e => setBalance(e.target.value)} />
        </div>
        <div className="field">
          <label className="field-label" htmlFor="bal-date">Fecha</label>
          <input id="bal-date" className="input" type="date" required value={date} onChange={e => setDate(e.target.value)} />
        </div>
      </div>
      {diff !== null && diff !== 0 && (
        <div className="callout">
          {diff > 0
            ? <>🎉 Tu dinero ganó <strong className="mono" style={{ color: 'var(--green)' }}>{fmt(diff)}</strong></>
            : <>Tu ahorro bajó <strong className="mono" style={{ color: 'var(--red)' }}>{fmt(-diff)}</strong> (puede pasar en fondos de inversión)</>}
        </div>
      )}
      {error && <div className="callout error" style={{ marginTop: 10 }}>{error}</div>}
      <Actions busy={busy} onCancel={onCancel} label="Actualizar saldo" disabled={balance === ''} />
    </form>
  );
}
