/**
 * ReviewRow.jsx — One imported transaction in ImportDetail: edit the name and
 * category inline, then ✓ to confirm it (Enter in the name field does the same).
 *
 * The row is "controlled": the parent owns the draft values so it can
 * pre-fill other rows of the same merchant after a confirmation.
 */

import { Check, CircleCheck, LoaderCircle, Pencil, Trash2 } from 'lucide-react';

import { fmt } from '../../pages/Dashboard.jsx';
import { fmtDay } from '../../utils/importFormat.js';
import CategorySelector from '../CategorySelector.jsx';
import SourceBadge from './SourceBadge.jsx';

export default function ReviewRow({
  txn, value, categories, dirty, propagated, saving,
  onChange, onConfirm, onEdit, onDelete,
}) {
  const pending = txn.needs_review;
  const isIncome = txn.type === 'income';

  return (
    <div className={`review-row${pending ? ' pending' : ''}`}>
      <div className="r-date">{fmtDay(txn.date)}</div>

      <div className="r-name">
        <input
          className="input"
          value={value.description}
          onChange={e => onChange({ description: e.target.value })}
          onKeyDown={e => { if (e.key === 'Enter' && value.description.trim()) onConfirm(); }}
          placeholder="Nombre de la transacción"
          aria-label="Nombre"
        />
        <div className="raw">
          <span title="Texto original del extracto">{txn.statement_description}</span>
          {pending && !propagated && <SourceBadge source={txn.suggestion_source} />}
          {propagated && <span className="badge similar" title="Copiado de otra transacción del mismo comercio">Igual que la anterior</span>}
          {txn.notes && <span>· {txn.notes}</span>}
        </div>
      </div>

      <div className="r-cat">
        <CategorySelector
          categories={categories}
          categoryId={value.category_id}
          subcategoryId={value.subcategory_id}
          onChange={(catId, subId) => onChange({ category_id: catId, subcategory_id: subId })}
        />
      </div>

      <div className="r-amount mono" style={{ color: isIncome ? 'var(--green)' : undefined }}>
        {isIncome ? '+' : ''}{fmt(txn.amount)}
      </div>

      <div className="r-actions">
        {pending || dirty ? (
          <button
            className="btn primary sm"
            onClick={onConfirm}
            disabled={saving || !value.description.trim()}
            title={pending ? 'Confirmar nombre y categoría' : 'Guardar cambios'}
          >
            {saving ? <LoaderCircle size={13} className="spin" /> : <Check size={13} />}
            {pending ? 'Confirmar' : 'Guardar'}
          </button>
        ) : (
          <span title="Categorizada" style={{ display: 'grid', placeItems: 'center', width: 34, color: 'var(--green)' }}>
            <CircleCheck size={17} />
          </span>
        )}
        <button className="btn icon ghost" onClick={onEdit} title="Editar fecha, monto, notas…" aria-label="Editar">
          <Pencil size={14} />
        </button>
        <button className="btn icon ghost" onClick={onDelete} title="Eliminar" aria-label="Eliminar" style={{ color: 'var(--red)' }}>
          <Trash2 size={14} />
        </button>
      </div>
    </div>
  );
}
