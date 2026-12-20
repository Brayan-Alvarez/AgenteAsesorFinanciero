/**
 * SavingsTab.jsx — "Ahorros" tab in Presupuesto: CDT, fondos y bolsillos.
 *
 * Totals at the top (how much is saved, what it earns per month, what it would
 * be in 12 months), one card per product, and the forms in modals.
 * Respects the "Grupo / persona" selector: a person sees their products plus
 * the ones shared with the whole group.
 */

import { useState } from 'react';
import { Plus } from 'lucide-react';

import { useAppContext } from '../../context/AppContext.jsx';
import {
  addSavingsMovement, createSavings, deleteSavings, deleteSavingsMovement, errorMessage, updateSavings, updateSavingsBalance,
} from '../../api/client.js';
import { fmt } from '../../utils/format.js';
import Modal from '../Modal.jsx';
import SavingsCard from './SavingsCard.jsx';
import { BalanceForm, MovementForm, ProductForm } from './SavingsForms.jsx';

export default function SavingsTab() {
  const { savings, reloadSavings, reloadTransactions, users, userFilter } = useAppContext();
  // { kind: 'new' | 'edit' | 'deposit' | 'withdrawal' | 'balance', product? }
  const [dialog, setDialog] = useState(null);
  const [error, setError] = useState(null);

  const visible = savings.filter(p => userFilter === 'all' || !p.user_id || p.user_id === userFilter);
  const total = visible.reduce((s, p) => s + p.balance, 0);
  const monthly = visible.reduce((s, p) => s + p.monthly_yield, 0);
  const in12 = visible.reduce((s, p) => s + p.value_in_12m, 0);

  const refresh = (withTransactions = false) =>
    Promise.all([reloadSavings(), withTransactions ? reloadTransactions() : null]);

  const close = () => setDialog(null);

  // Actions outside forms (delete, close): show a message on the page if they fail
  const run = async (action, withTransactions = false) => {
    setError(null);
    try {
      await action();
      await refresh(withTransactions);
    } catch (err) {
      setError(errorMessage(err));
    }
  };

  const titles = {
    new: 'Nuevo ahorro',
    edit: 'Editar ahorro',
    deposit: `Ahorrar en ${dialog?.product?.name}`,
    withdrawal: `Retirar de ${dialog?.product?.name}`,
    balance: `Actualizar saldo de ${dialog?.product?.name}`,
  };

  return (
    <>
      <div className="grid grid-3" style={{ marginBottom: 20 }}>
        <div className="card">
          <div className="kpi-label">Tienes ahorrado</div>
          <div className="kpi-value mono" style={{ color: 'var(--green)' }}>{fmt(total, { compact: true })}</div>
          <div className="kpi-foot">{visible.length} producto{visible.length === 1 ? '' : 's'}</div>
        </div>
        <div className="card">
          <div className="kpi-label">Tu dinero gana al mes</div>
          <div className="kpi-value mono">≈ {fmt(monthly, { compact: true })}</div>
          <div className="kpi-foot">Según la tasa de cada producto</div>
        </div>
        <div className="card">
          <div className="kpi-label">En 12 meses tendrías</div>
          <div className="kpi-value mono">≈ {fmt(in12, { compact: true })}</div>
          <div className="kpi-foot">Solo con rendimientos, sin nuevos aportes</div>
        </div>
      </div>

      <div style={{ display: 'flex', justifyContent: 'flex-end', marginBottom: 16 }}>
        <button className="btn primary" onClick={() => setDialog({ kind: 'new' })}>
          <Plus size={16} /> Nuevo ahorro
        </button>
      </div>

      {error && <div className="callout error" style={{ marginBottom: 16 }}>{error}</div>}

      {visible.length === 0 ? (
        <div className="card" style={{ padding: '40px 24px', textAlign: 'center' }}>
          <div style={{ fontSize: 34, marginBottom: 10 }}>🐷</div>
          <div style={{ fontWeight: 600, fontSize: 16 }}>Registra tus ahorros</div>
          <div style={{ color: 'var(--text-dim)', fontSize: 14, margin: '8px auto 18px', maxWidth: 460, lineHeight: 1.6 }}>
            Agrega tus bolsillos, CDT y fondos de inversión con su saldo y su tasa: verás cuánto
            gana tu dinero y cuánto tendrás más adelante.
          </div>
          <button className="btn primary" onClick={() => setDialog({ kind: 'new' })}><Plus size={16} /> Agregar mi primer ahorro</button>
        </div>
      ) : (
        <div className="grid grid-2">
          {visible.map(p => (
            <SavingsCard
              key={p.id}
              product={p}
              owner={users.find(u => u.id === p.user_id)}
              onDeposit={() => setDialog({ kind: 'deposit', product: p })}
              onWithdraw={() => setDialog({ kind: 'withdrawal', product: p })}
              onUpdateBalance={() => setDialog({ kind: 'balance', product: p })}
              onEdit={() => setDialog({ kind: 'edit', product: p })}
              onClose={() => window.confirm(`¿Cerrar “${p.name}”? Dejará de aparecer aquí; su historial se conserva.${p.balance > 0 ? ` Recuerda retirar o mover sus ${fmt(p.balance)} primero.` : ''}`)
                                 && run(() => updateSavings(p.id, { status: 'closed' }))}
              onDelete={() => window.confirm(`¿Eliminar “${p.name}” y su historial? Lo que ya quedó registrado en tus movimientos del mes se conserva.`)
                                  && run(() => deleteSavings(p.id))}
              onDeleteMovement={(m) => window.confirm('¿Eliminar este movimiento? El saldo se recalculará.')
                                         && run(() => deleteSavingsMovement(m.id), Boolean(m.transaction_id))}
            />
          ))}
        </div>
      )}

      <Modal open={Boolean(dialog)} onClose={close} title={dialog ? titles[dialog.kind] : ''}>
        {dialog?.kind === 'new' && (
          <ProductForm users={users} defaultUserId={userFilter !== 'all' ? userFilter : undefined} onCancel={close}
                       onSave={async data => { await createSavings(data); await refresh(); close(); }} />
        )}
        {dialog?.kind === 'edit' && (
          <ProductForm initial={dialog.product} users={users} onCancel={close}
                       onSave={async data => { await updateSavings(dialog.product.id, data); await refresh(); close(); }} />
        )}
        {(dialog?.kind === 'deposit' || dialog?.kind === 'withdrawal') && (
          <MovementForm product={dialog.product} type={dialog.kind} users={users} onCancel={close}
                        onSave={async data => { await addSavingsMovement(dialog.product.id, data); await refresh(data.record_transaction); close(); }} />
        )}
        {dialog?.kind === 'balance' && (
          <BalanceForm product={dialog.product} onCancel={close}
                       onSave={async data => { await updateSavingsBalance(dialog.product.id, data); await refresh(); close(); }} />
        )}
      </Modal>
    </>
  );
}
