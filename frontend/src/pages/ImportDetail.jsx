/**
 * ImportDetail.jsx — /extractos/:importId
 *
 * Everything one statement import created, with inline categorization:
 *   - Rename + pick category per row, ✓ to confirm (POST /api/imports/review).
 *     Each confirmation teaches the app: next month that merchant arrives
 *     already named and categorized ("Tu regla").
 *   - Confirming a row pre-fills the other pending rows of the SAME merchant
 *     (e.g. 6 × "SANTAMARIA TRADE SAS") so they only need a ✓.
 *   - Full edit (date, amount, notes) reuses TxnForm; delete per row or the
 *     whole import.
 */

import { useCallback, useEffect, useMemo, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { ArrowLeft, Brain, CircleCheck, LoaderCircle, Trash2 } from 'lucide-react';

import { useAppContext } from '../context/AppContext.jsx';
import { deleteImport, getImport, reviewImportedTransactions } from '../api/client.js';
import { fmt } from '../utils/format.js';
import { fmtDayYear, fmtRange, merchantGroupKey } from '../utils/importFormat.js';
import Avatar from '../components/Avatar.jsx';
import Modal from '../components/Modal.jsx';
import TxnForm from '../components/TxnForm.jsx';
import ReviewRow from '../components/imports/ReviewRow.jsx';

// API row → the shape TxnForm expects
const toFormTxn = (t) => ({
  id: t.id, userId: t.user_id, date: t.date, desc: t.description,
  categoryId: t.category_id, subcategoryId: t.subcategory_id,
  amount: t.amount, type: t.type, notes: t.notes,
});

const valueOf = (t) => ({
  description: t.description ?? '', category_id: t.category_id, subcategory_id: t.subcategory_id ?? null,
});

const sameValue = (a, b) =>
  a.description === b.description && a.category_id === b.category_id && (a.subcategory_id ?? null) === (b.subcategory_id ?? null);

export default function ImportDetail() {
  const { importId } = useParams();
  const navigate = useNavigate();
  const {
    categories, getUser, updateTransaction, deleteTransaction, applyTransactionUpdates, reloadTransactions,
  } = useAppContext();
  const activeCategories = useMemo(() => categories.filter(c => c.is_active !== false), [categories]);

  const [imp,        setImp]        = useState(null);
  const [loadError,  setLoadError]  = useState(null);
  const [filter,     setFilter]     = useState('pending');
  const [drafts,     setDrafts]     = useState({});        // txn id → edited {description, category_id, subcategory_id}
  const [propagated, setPropagated] = useState(new Set()); // ids pre-filled from another row
  const [justDone,   setJustDone]   = useState(new Set()); // confirmed in this visit — stay visible in "pendientes"
  const [savingIds,  setSavingIds]  = useState(new Set());
  const [bulkSaving, setBulkSaving] = useState(false);
  const [notice,     setNotice]     = useState(null);      // { text, ids } after propagation
  const [editing,    setEditing]    = useState(null);      // txn open in TxnForm

  const load = useCallback(async () => {
    try {
      const data = await getImport(importId);
      setImp(data);
      return data;
    } catch (err) {
      console.error('Failed to load import:', err);
      setLoadError(err.response?.status === 404 ? 'Esta importación ya no existe.' : 'No pudimos cargar la importación.');
      return null;
    }
  }, [importId]);

  useEffect(() => {
    load().then(data => {
      // Nothing pending → open directly on "Todas"
      if (data && !data.transactions.some(t => t.needs_review)) setFilter('all');
    });
  }, [load]);

  const txns       = useMemo(() => imp?.transactions ?? [], [imp]);
  const pending    = txns.filter(t => t.needs_review);
  const reviewedN  = txns.length - pending.length;
  const total      = txns.filter(t => t.type === 'expense').reduce((s, t) => s + t.amount, 0);
  const visible    = filter === 'pending' ? txns.filter(t => t.needs_review || justDone.has(t.id)) : txns;
  const ruleReady  = pending.filter(t => t.suggestion_source === 'user_rule' && !drafts[t.id]);

  const currentValue = (t) => drafts[t.id] ?? valueOf(t);

  const changeDraft = (t, patch) => {
    setDrafts(prev => ({ ...prev, [t.id]: { ...currentValue(t), ...patch } }));
    setPropagated(prev => { const n = new Set(prev); n.delete(t.id); return n; });
  };

  // Replace rows with the API's updated versions (keeping the joined fields we already have)
  const mergeUpdated = (updatedRows) => {
    const byId = new Map(updatedRows.map(r => [r.id, r]));
    setImp(prev => ({
      ...prev,
      transactions: prev.transactions.map(t => byId.has(t.id) ? { ...t, ...byId.get(t.id) } : t),
    }));
    setDrafts(prev => { const n = { ...prev }; updatedRows.forEach(r => delete n[r.id]); return n; });
    setPropagated(prev => { const n = new Set(prev); updatedRows.forEach(r => n.delete(r.id)); return n; });
    setJustDone(prev => new Set([...prev, ...updatedRows.map(r => r.id)]));
    applyTransactionUpdates(updatedRows);   // keep Transacciones / Dashboard in sync
  };

  const review = async (items) => {
    const ids = items.map(i => i.id);
    setSavingIds(prev => new Set([...prev, ...ids]));
    try {
      const updated = await reviewImportedTransactions(items);
      mergeUpdated(updated);
      return updated;
    } finally {
      setSavingIds(prev => { const n = new Set(prev); ids.forEach(id => n.delete(id)); return n; });
    }
  };

  const confirmRow = async (t) => {
    const value = currentValue(t);
    try {
      await review([{ id: t.id, ...value }]);
    } catch (err) {
      console.error('Failed to confirm transaction:', err);
      setNotice({ text: 'No pudimos guardar. Inténtalo de nuevo.', ids: [] });
      return;
    }
    // Other pending rows of the same merchant the user hasn't touched get the
    // same name/category pre-filled, so confirming them is a single click
    const group = merchantGroupKey(t.statement_description);
    const siblings = pending.filter(o =>
      o.id !== t.id && !drafts[o.id] && merchantGroupKey(o.statement_description) === group);
    if (siblings.length === 0) return;
    const toPrefill = siblings.filter(o => !sameValue(valueOf(o), value));
    if (toPrefill.length > 0) {
      setDrafts(prev => {
        const n = { ...prev };
        toPrefill.forEach(o => { n[o.id] = { ...value }; });
        return n;
      });
      setPropagated(prev => new Set([...prev, ...toPrefill.map(o => o.id)]));
    }
    setNotice({
      text: `Hay ${siblings.length} más de “${t.statement_description}”: les pusimos “${value.description}” con la misma categoría.`,
      ids: siblings.map(o => o.id),
    });
  };

  const confirmMany = async (rows) => {
    setBulkSaving(true);
    try {
      await review(rows.map(t => (drafts[t.id] ? { id: t.id, ...drafts[t.id] } : { id: t.id })));
      setNotice(null);
    } catch (err) {
      console.error('Bulk confirm failed:', err);
      setNotice({ text: 'No pudimos guardar. Inténtalo de nuevo.', ids: [] });
    } finally {
      setBulkSaving(false);
    }
  };

  const removeRow = async (t) => {
    if (!confirm(`¿Eliminar “${t.description}” (${fmt(t.amount)})?`)) return;
    try {
      await deleteTransaction(t.id);
      setImp(prev => ({ ...prev, transactions: prev.transactions.filter(o => o.id !== t.id) }));
    } catch (err) {
      console.error('Failed to delete transaction:', err);
    }
  };

  const removeImport = async () => {
    const n = txns.length;
    if (!confirm(`¿Eliminar esta importación y sus ${n} transacciones? Las que registraste a mano no se tocan.`)) return;
    try {
      await deleteImport(importId);
      await reloadTransactions();
      navigate('/extractos');
    } catch (err) {
      console.error('Failed to delete import:', err);
    }
  };

  // TxnForm (full edit) — the backend marks it reviewed and learns the rule
  const saveFullEdit = async (data) => {
    try {
      await updateTransaction(data.id, data);
      setEditing(null);
      const fresh = await load();
      if (fresh) setJustDone(prev => new Set([...prev, data.id]));
    } catch (err) {
      console.error('Failed to save transaction:', err);
    }
  };

  if (loadError) {
    return (
      <div>
        <BackLink onClick={() => navigate('/extractos')} />
        <div className="callout error">{loadError}</div>
      </div>
    );
  }
  if (!imp) {
    return <div style={{ padding: 60, textAlign: 'center', color: 'var(--text-dim)' }}>Cargando…</div>;
  }

  const user = getUser(imp.user_id) ?? imp.users;
  const pct  = txns.length ? Math.round((reviewedN / txns.length) * 100) : 100;

  return (
    <div>
      {/* ── Header ──────────────────────────────────────────────────────── */}
      <div className="topbar">
        <div>
          <BackLink onClick={() => navigate('/extractos')} />
          <h1 className="page-title">
            {imp.bank}{imp.card_last4 && <span className="mono" style={{ color: 'var(--text-dim)', fontWeight: 400 }}> ····{imp.card_last4}</span>}
          </h1>
          <div className="page-sub" style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
            <Avatar user={user} /> {user?.name} · {fmtRange(imp.date_from, imp.date_to)} · importado el {fmtDayYear(imp.created_at)}
          </div>
        </div>
        <button className="btn ghost" style={{ color: 'var(--red)' }} onClick={removeImport}>
          <Trash2 size={15} /> Eliminar importación
        </button>
      </div>

      {/* ── Progress ────────────────────────────────────────────────────── */}
      <div className="grid grid-3" style={{ marginBottom: 18 }}>
        <div className="card">
          <div className="kpi-label">Categorizadas</div>
          <div className="kpi-value mono">{reviewedN}<span style={{ color: 'var(--text-mute)', fontSize: 20 }}> / {txns.length}</span></div>
          <div className="bar" style={{ marginTop: 12 }}>
            <div className="bar-fill" style={{ width: `${pct}%`, background: pending.length ? 'var(--amber)' : 'var(--green)' }} />
          </div>
        </div>
        <div className="card">
          <div className="kpi-label">Total importado</div>
          <div className="kpi-value mono">{fmt(total, { compact: true })}</div>
          <div className="kpi-foot">{imp.rows_in_file} movimientos en el archivo</div>
        </div>
        <div className="card">
          <div className="kpi-label">Del extracto</div>
          <div style={{ fontSize: 13, color: 'var(--text-dim)', marginTop: 8, lineHeight: 1.8 }}>
            ✅ {imp.rows_imported} importadas<br />
            {imp.rows_merged > 0 && <>🔄 {imp.rows_merged} suscripciones con monto real<br /></>}
            ⏭️ {imp.rows_skipped} no importadas
          </div>
        </div>
      </div>

      {pending.length === 0 && txns.length > 0 && (
        <div className="callout" style={{ marginBottom: 18, alignItems: 'center', borderColor: 'rgba(52,211,153,0.35)' }}>
          <CircleCheck size={16} style={{ color: 'var(--green)', flexShrink: 0 }} />
          <span>¡Todo categorizado! La próxima vez estos comercios llegarán con su nombre y categoría.</span>
        </div>
      )}

      {/* ── Toolbar ─────────────────────────────────────────────────────── */}
      <div className="filters" style={{ justifyContent: 'space-between' }}>
        <div className="seg">
          <button className={filter === 'pending' ? 'active' : ''} onClick={() => { setFilter('pending'); setJustDone(new Set()); }}>
            Por categorizar ({pending.length})
          </button>
          <button className={filter === 'all' ? 'active' : ''} onClick={() => setFilter('all')}>
            Todas ({txns.length})
          </button>
        </div>
        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
          {ruleReady.length > 0 && (
            <button className="btn" onClick={() => confirmMany(ruleReady)} disabled={bulkSaving}
                    title="Las que ya vienen categorizadas según tus decisiones anteriores">
              <Brain size={14} style={{ color: 'var(--green)' }} /> Confirmar {ruleReady.length} de tus reglas
            </button>
          )}
          {pending.length > 0 && (
            <button className="btn" disabled={bulkSaving}
                    onClick={() => confirm(`¿Confirmar las ${pending.length} pendientes con el nombre y la categoría que tienen ahora?`)
                                    && confirmMany(pending)}>
              {bulkSaving ? <LoaderCircle size={14} className="spin" /> : <CircleCheck size={14} />}
              Confirmar todas ({pending.length})
            </button>
          )}
        </div>
      </div>

      {notice && (
        <div className="callout" style={{ marginBottom: 14, alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap' }}>
          <span>{notice.text}</span>
          <div style={{ display: 'flex', gap: 8 }}>
            {notice.ids.length > 0 && (
              <button className="btn sm primary" disabled={bulkSaving}
                      onClick={() => confirmMany(txns.filter(t => notice.ids.includes(t.id) && t.needs_review))}>
                Confirmar {notice.ids.length === 1 ? 'esa' : `esas ${notice.ids.length}`}
              </button>
            )}
            <button className="btn sm ghost" onClick={() => setNotice(null)}>Cerrar</button>
          </div>
        </div>
      )}

      {/* ── Rows ────────────────────────────────────────────────────────── */}
      <div className="card flush">
        {visible.length === 0 ? (
          <div style={{ padding: 48, textAlign: 'center', color: 'var(--text-mute)' }}>
            {txns.length === 0 ? 'Esta importación no tiene transacciones.' : 'No hay transacciones pendientes 🎉'}
          </div>
        ) : visible.map(t => {
          const value = currentValue(t);
          return (
            <ReviewRow
              key={t.id}
              txn={t}
              value={value}
              categories={activeCategories}
              dirty={!!drafts[t.id] && !sameValue(drafts[t.id], valueOf(t))}
              propagated={propagated.has(t.id)}
              saving={savingIds.has(t.id)}
              onChange={patch => changeDraft(t, patch)}
              onConfirm={() => confirmRow(t)}
              onEdit={() => setEditing(toFormTxn({ ...t, ...value }))}
              onDelete={() => removeRow(t)}
            />
          );
        })}
      </div>

      <Modal open={!!editing} onClose={() => setEditing(null)} title="Editar transacción">
        {editing && (
          <TxnForm
            initial={editing}
            onSave={saveFullEdit}
            onCancel={() => setEditing(null)}
            onDelete={async () => {
              const t = txns.find(o => o.id === editing.id);
              setEditing(null);
              if (t) await removeRow(t);
            }}
          />
        )}
      </Modal>
    </div>
  );
}

function BackLink({ onClick }) {
  return (
    <button className="card-action" onClick={onClick}
            style={{ display: 'inline-flex', alignItems: 'center', gap: 4, marginBottom: 8 }}>
      <ArrowLeft size={13} /> Extractos
    </button>
  );
}
