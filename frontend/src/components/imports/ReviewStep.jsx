/**
 * ReviewStep.jsx — Step 2 of the import wizard: decide what gets imported.
 *
 * The preview from the backend already classifies every row:
 *   duplicate        → looks like something you registered by hand (same amount, ±1 day)
 *   subscription     → a charge of one of your subscriptions
 *   new              → nothing similar registered
 *   credit           → refund / credit to the card (off by default)
 *   already_imported → came in a previous import (same bank transaction number)
 *
 * Every row starts with the backend's default_action; the user can flip any of
 * them. Nothing is saved until "Importar" — that sends the decisions to
 * POST /api/imports.
 */

import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  ArrowLeft, Check, ChevronDown, ChevronRight, CircleAlert, LoaderCircle, RefreshCw, Sparkles,
} from 'lucide-react';

import { useAppContext } from '../../context/AppContext.jsx';
import { commitImport, getImports } from '../../api/client.js';
import { fmt } from '../../pages/Dashboard.jsx';
import { categoryInfo, fmtDay, fmtRange, monthsInRange } from '../../utils/importFormat.js';
import Avatar from '../Avatar.jsx';
import Toast from '../Toast.jsx';
import SourceBadge from './SourceBadge.jsx';

const ORIGIN_LABELS = {
  manual:       'Registrada a mano',
  recurring:    'Gasto fijo',
  debt:         'Cuota de crédito',
  subscription: 'Suscripción',
};

export default function ReviewStep({ preview, onBack, onDone }) {
  const { categories, getUser } = useAppContext();
  const rows = preview.rows;
  const user = getUser(preview.user_id);

  // Default range = billing period (or the rows' own min/max if the PDF had none)
  const dates = rows.map(r => r.date).sort();
  const periodFrom = preview.period_start ?? dates[0];
  const periodTo   = preview.period_end ?? dates[dates.length - 1];

  const [dateFrom, setDateFrom] = useState(periodFrom);
  const [dateTo,   setDateTo]   = useState(periodTo);
  const [actions,  setActions]  = useState(() => Object.fromEntries(rows.map(r => [r.index, r.default_action])));
  const [saving,   setSaving]   = useState(false);
  const [error,    setError]    = useState(null);
  const [otherOwner, setOtherOwner] = useState(null);
  // Gemini failed while preparing the preview → warn (the import still works without it)
  const [showAiWarning, setShowAiWarning] = useState(Boolean(preview.ai_warning));
  const closeAiWarning = useCallback(() => setShowAiWarning(false), []);

  // Gentle warning if this card was imported before for the OTHER user
  useEffect(() => {
    if (!preview.card_last4) return;
    getImports()
      .then(list => {
        const prev = list.find(i => i.card_last4 === preview.card_last4 && i.bank === preview.bank
                                    && i.user_id !== preview.user_id);
        if (prev) setOtherOwner(getUser(prev.user_id) ?? prev.users);
      })
      .catch(() => { /* only a hint — ignore failures */ });
  }, [preview, getUser]);

  const setAction = (index, action) => setActions(prev => ({ ...prev, [index]: action }));
  const setMany = (list, action) => setActions(prev => {
    const next = { ...prev };
    list.forEach(r => { next[r.index] = action; });
    return next;
  });

  const visible = useMemo(
    () => rows.filter(r => r.date >= dateFrom && r.date <= dateTo),
    [rows, dateFrom, dateTo],
  );
  const groups = useMemo(() => {
    const g = { duplicate: [], subscription: [], new: [], credit: [], already_imported: [] };
    visible.forEach(r => g[r.status]?.push(r));
    return g;
  }, [visible]);

  const decidable = visible.filter(r => r.status !== 'already_imported');
  const toImport  = decidable.filter(r => actions[r.index] === 'import');
  const toMerge   = decidable.filter(r => actions[r.index] === 'merge');
  const skipped   = rows.length - toImport.length - toMerge.length;
  const importTotal = toImport.filter(r => !r.is_credit).reduce((s, r) => s + r.amount, 0);

  const commit = async () => {
    setSaving(true);
    setError(null);
    try {
      const result = await commitImport({
        user_id:      preview.user_id,
        bank:         preview.bank,
        card_last4:   preview.card_last4,
        period_start: preview.period_start,
        period_end:   preview.period_end,
        file_name:    preview.file_name,
        date_from:    dateFrom,
        date_to:      dateTo,
        rows_in_file: rows.length,
        rows:         decidable.map(r => buildCommitRow(r, actions[r.index])),
      });
      onDone(result);
    } catch (err) {
      console.error('Failed to commit import:', err);
      setError('No pudimos guardar la importación. Inténtalo de nuevo.');
      setSaving(false);
    }
  };

  const presets = monthsInRange(periodFrom, periodTo);

  const aiWarning = preview.ai_warning;

  return (
    <div>
      {showAiWarning && aiWarning && (
        <Toast tone="warn" title="⚠️ La IA no pudo ayudar esta vez" onClose={closeAiWarning}>
          {aiWarning.message}
          {aiWarning.missing_suggestions > 0 && (
            <> {aiWarning.missing_suggestions} comercio{aiWarning.missing_suggestions === 1 ? '' : 's'} quedaron
              en “Gastos varios”; los categorizas después de importar.</>
          )}
          {aiWarning.subscriptions_affected && (
            <> Puede que alguna suscripción no se haya reconocido: revisa que no quede duplicada.</>
          )}
        </Toast>
      )}

      {/* ── Statement summary + date range ─────────────────────────────── */}
      <div className="card" style={{ marginBottom: 18 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 14, flexWrap: 'wrap' }}>
          <div style={{ fontSize: 26 }}>💳</div>
          <div style={{ flex: 1, minWidth: 200 }}>
            <div style={{ fontWeight: 600, fontSize: 16 }}>
              {preview.bank}
              {preview.card_last4 && <span className="mono" style={{ color: 'var(--text-dim)' }}> ····{preview.card_last4}</span>}
            </div>
            <div style={{ fontSize: 13, color: 'var(--text-dim)', marginTop: 2 }}>
              Periodo {fmtRange(periodFrom, periodTo)} · {rows.length} movimientos
            </div>
          </div>
          <span style={{ display: 'inline-flex', alignItems: 'center', gap: 8, fontSize: 13 }}>
            <Avatar user={user} size="lg" /> {user?.name}
          </span>
        </div>

        {otherOwner && (
          <div className="callout warn" style={{ marginTop: 14 }}>
            <CircleAlert size={16} style={{ color: 'var(--amber)', flexShrink: 0, marginTop: 2 }} />
            <span>Esta tarjeta la importaste antes para <strong>{otherOwner.name}</strong>. Si te equivocaste de persona, vuelve atrás y cámbiala.</span>
          </div>
        )}

        <div style={{ borderTop: '1px solid var(--border)', margin: '16px 0 14px' }} />

        <div style={{ display: 'flex', alignItems: 'flex-end', gap: 12, flexWrap: 'wrap' }}>
          <div>
            <label className="field-label">Importar desde</label>
            <input type="date" className="input" value={dateFrom} max={dateTo}
                   onChange={e => e.target.value && setDateFrom(e.target.value)} />
          </div>
          <div>
            <label className="field-label">Hasta</label>
            <input type="date" className="input" value={dateTo} min={dateFrom}
                   onChange={e => e.target.value && setDateTo(e.target.value)} />
          </div>
          <div className="choice" style={{ paddingBottom: 4 }}>
            <button className={dateFrom === periodFrom && dateTo === periodTo ? 'on' : ''}
                    onClick={() => { setDateFrom(periodFrom); setDateTo(periodTo); }}>
              Todo el extracto
            </button>
            {presets.map(m => (
              <button key={m.key}
                      className={dateFrom === m.from && dateTo === m.to ? 'on' : ''}
                      onClick={() => { setDateFrom(m.from); setDateTo(m.to); }}>
                Solo {m.label}
              </button>
            ))}
          </div>
        </div>
        {visible.length < rows.length && (
          <div style={{ fontSize: 12, color: 'var(--text-mute)', marginTop: 10 }}>
            {rows.length - visible.length} movimientos quedan fuera del rango y no se importarán.
          </div>
        )}
      </div>

      {preview.ai_suggestions > 0 && (
        <div className="callout" style={{ marginBottom: 18, alignItems: 'center' }}>
          <Sparkles size={15} style={{ color: 'var(--accent)', flexShrink: 0 }} />
          <span>La IA sugirió nombre y categoría para {preview.ai_suggestions} comercios nuevos. Las revisas después de importar.</span>
        </div>
      )}

      {/* ── 1. Possible duplicates ─────────────────────────────────────── */}
      {groups.duplicate.length > 0 && (
        <Section
          tone="var(--amber)"
          icon="⚠️"
          title="Posibles duplicados"
          count={groups.duplicate.length}
          desc="Mismo monto y mismo día (o un día de diferencia) que algo que ya registraste."
          actions={
            <div className="choice">
              <button onClick={() => setMany(groups.duplicate, 'skip')}>Ignorar todos</button>
              <button onClick={() => setMany(groups.duplicate, 'import')}>Importar todos</button>
            </div>
          }
        >
          {groups.duplicate.map(r => (
            <DuplicateItem key={r.index} row={r} action={actions[r.index]}
                           onChange={a => setAction(r.index, a)} categories={categories} />
          ))}
        </Section>
      )}

      {/* ── 2. Subscriptions ───────────────────────────────────────────── */}
      {groups.subscription.length > 0 && (
        <Section
          tone="var(--primary)"
          icon="🔄"
          title="Cobros de suscripciones"
          count={groups.subscription.length}
          desc="El monto real del banco reemplaza el estimado (útil para cobros en dólares)."
        >
          {groups.subscription.map(r => (
            <SubscriptionItem key={r.index} row={r} action={actions[r.index]}
                              onChange={a => setAction(r.index, a)} />
          ))}
        </Section>
      )}

      {/* ── 3. New ─────────────────────────────────────────────────────── */}
      {groups.new.length > 0 && (
        <Section
          icon="🆕"
          title="Nuevas"
          count={groups.new.length}
          desc="Quedarán “por categorizar” para que confirmes nombre y categoría."
          actions={
            <SelectAll
              rows={groups.new}
              actions={actions}
              onChange={on => setMany(groups.new, on ? 'import' : 'skip')}
            />
          }
        >
          {groups.new.map(r => (
            <SelectableRow key={r.index} row={r} categories={categories}
                           checked={actions[r.index] === 'import'}
                           onToggle={() => setAction(r.index, actions[r.index] === 'import' ? 'skip' : 'import')} />
          ))}
        </Section>
      )}

      {/* ── 4. Credits / refunds ───────────────────────────────────────── */}
      {groups.credit.length > 0 && (
        <Section
          icon="↩️"
          title="Devoluciones y abonos"
          count={groups.credit.length}
          desc="No se importan por defecto. Si marcas alguna, entra como ingreso."
        >
          {groups.credit.map(r => (
            <SelectableRow key={r.index} row={r} categories={categories} credit
                           checked={actions[r.index] === 'import'}
                           onToggle={() => setAction(r.index, actions[r.index] === 'import' ? 'skip' : 'import')} />
          ))}
        </Section>
      )}

      {/* ── 5. Already imported (collapsed, read-only) ─────────────────── */}
      {groups.already_imported.length > 0 && <AlreadyImported rows={groups.already_imported} />}

      {visible.length === 0 && (
        <div className="card" style={{ textAlign: 'center', color: 'var(--text-mute)', padding: 40 }}>
          No hay movimientos en ese rango de fechas.
        </div>
      )}

      {error && <div className="callout error" style={{ marginTop: 14 }}>{error}</div>}

      {/* ── Sticky summary + confirm ───────────────────────────────────── */}
      <div className="sticky-bar">
        <div style={{ fontSize: 13, color: 'var(--text-dim)', lineHeight: 1.5 }}>
          <span style={{ color: 'var(--text)', fontWeight: 600 }}>{toImport.length}</span> se importarán
          {' · '}<span className="mono" style={{ color: 'var(--text)' }}>{fmt(importTotal)}</span>
          {toMerge.length > 0 && <> · {toMerge.length} suscripci{toMerge.length === 1 ? 'ón' : 'ones'} con monto real</>}
          {skipped > 0 && <> · {skipped} no se importan</>}
        </div>
        <div style={{ display: 'flex', gap: 8 }}>
          <button className="btn ghost" onClick={onBack} disabled={saving}>
            <ArrowLeft size={15} /> Atrás
          </button>
          <button
            className="btn primary"
            onClick={commit}
            disabled={saving || (toImport.length === 0 && toMerge.length === 0)}
          >
            {saving
              ? <><LoaderCircle size={15} className="spin" /> Importando…</>
              : <><Check size={15} /> Importar {toImport.length > 0 ? toImport.length : ''}</>}
          </button>
        </div>
      </div>
    </div>
  );
}

/** Translate a preview row + the user's decision into the commit payload row. */
function buildCommitRow(row, action) {
  const sub = row.subscription;
  // Link the new/merged transaction to the subscription only when it IS that
  // month's charge: merging, or importing when the month had no auto-transaction.
  const linked = Boolean(sub) && (action === 'merge' || (action === 'import' && !sub.transaction));
  return {
    date:                 row.date,
    description:          row.description,
    merchant_key:         row.merchant_key,
    amount:               row.amount,
    external_ref:         row.external_ref,
    notes:                row.notes,
    is_credit:            row.is_credit,
    action,
    display_name:         row.suggestion?.display_name ?? null,
    category_id:          row.suggestion?.category_id ?? null,
    subcategory_id:       row.suggestion?.subcategory_id ?? null,
    suggestion_source:    row.suggestion?.source ?? null,
    subscription_id:      linked ? sub.id : null,
    merge_transaction_id: action === 'merge' ? sub?.transaction?.id ?? null : null,
    // First confirmed match via AI/name → remember it on the subscription
    link_subscription:    linked && sub.via !== 'link',
  };
}

// ── Building blocks ───────────────────────────────────────────────────────────

function Section({ icon, title, count, desc, actions, tone, children }) {
  return (
    <div className="card flush imp-section" style={tone ? { borderColor: `color-mix(in srgb, ${tone} 35%, var(--border))` } : undefined}>
      <div className="imp-section-head">
        <div>
          <div className="imp-section-title">
            <span>{icon}</span> {title} <span className="count">{count}</span>
          </div>
          {desc && <div className="imp-section-desc">{desc}</div>}
        </div>
        {actions}
      </div>
      {children}
    </div>
  );
}

function SuggestedCategory({ suggestion, categories }) {
  if (!suggestion) return null;
  const info = categoryInfo(categories, suggestion.category_id, suggestion.subcategory_id);
  return (
    <>
      <span>→ {info.icon} {suggestion.display_name}</span>
      <span style={{ opacity: 0.5 }}>·</span>
      <span>{info.label}</span>
      <SourceBadge source={suggestion.source} />
    </>
  );
}

function SelectableRow({ row, checked, onToggle, categories, credit = false }) {
  return (
    <div className={`imp-row${checked ? '' : ' muted'}`} onClick={onToggle} style={{ cursor: 'pointer' }}>
      <button className={`check${checked ? ' on' : ''}`} aria-label={checked ? 'No importar' : 'Importar'}
              onClick={e => { e.stopPropagation(); onToggle(); }}>
        {checked && <Check size={13} />}
      </button>
      <div className="date">{fmtDay(row.date)}</div>
      <div className="main">
        <div className="title">{row.description}</div>
        <div className="meta">
          <SuggestedCategory suggestion={row.suggestion} categories={categories} />
          {row.notes && <span style={{ opacity: 0.8 }}>· {row.notes}</span>}
        </div>
      </div>
      <div className="amount mono" style={{ color: credit ? 'var(--green)' : undefined }}>
        {credit ? '+' : ''}{fmt(row.amount)}
      </div>
    </div>
  );
}

function SelectAll({ rows, actions, onChange }) {
  const selected = rows.filter(r => actions[r.index] === 'import').length;
  const all = selected === rows.length;
  return (
    <button className="btn sm" onClick={() => onChange(!all)}>
      <span className={`check${all ? ' on' : ''}`} style={{ width: 16, height: 16 }}>{all && <Check size={11} />}</span>
      {all ? 'Quitar todas' : `Seleccionar todas (${selected}/${rows.length})`}
    </button>
  );
}

function DuplicateItem({ row, action, onChange, categories }) {
  const txn = row.duplicate.transaction;
  const info = categoryInfo(categories, txn.category_id, txn.subcategory_id);
  return (
    <div style={{ padding: '14px 20px', borderBottom: '1px solid var(--border)' }}>
      <div className="compare">
        <div className="side">
          <div className="lbl">En el extracto</div>
          <div className="txt">{row.description}</div>
          <div className="sub"><span className="mono">{fmt(row.amount)}</span> · {fmtDay(row.date)}</div>
        </div>
        <div className="side">
          <div className="lbl">{ORIGIN_LABELS[txn.origin] ?? 'Ya registrada'}</div>
          <div className="txt">{info.icon} {txn.description}</div>
          <div className="sub"><span className="mono">{fmt(txn.amount)}</span> · {fmtDay(txn.date)} · {info.label}</div>
        </div>
      </div>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 10, marginTop: 10, flexWrap: 'wrap' }}>
        <span className="badge warn">
          {row.duplicate.level === 'exact' ? 'Mismo día y monto' : '1 día de diferencia, mismo monto'}
        </span>
        <div className="choice">
          <button className={action === 'skip' ? 'on skip' : ''} onClick={() => onChange('skip')}>
            Ya la tengo · ignorar
          </button>
          <button className={action === 'import' ? 'on' : ''} onClick={() => onChange('import')}>
            Es distinta · importar
          </button>
        </div>
      </div>
    </div>
  );
}

const VIA_LABELS = {
  link: { text: 'Vinculada', tone: 'rule' },
  name: { text: 'Por nombre', tone: 'similar' },
  ai:   { text: 'Sugerida por IA', tone: 'ai' },
};

function SubscriptionItem({ row, action, onChange }) {
  const sub = row.subscription;
  const txn = sub.transaction;
  const via = VIA_LABELS[sub.via];
  const diff = txn ? row.amount - txn.amount : 0;

  return (
    <div style={{ padding: '14px 20px', borderBottom: '1px solid var(--border)' }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 12, flexWrap: 'wrap' }}>
        <div style={{
          width: 36, height: 36, borderRadius: 10, display: 'grid', placeItems: 'center', fontSize: 17,
          background: `${sub.color}22`, flexShrink: 0,
        }}>{sub.icon}</div>
        <div style={{ flex: 1, minWidth: 180 }}>
          <div style={{ fontWeight: 500, display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
            {sub.name} <span className={`badge ${via.tone}`}>{via.text}</span>
          </div>
          <div style={{ fontSize: 12, color: 'var(--text-mute)', marginTop: 3 }}>
            Extracto: “{row.description}” · {fmtDay(row.date)}
          </div>
        </div>
        <div style={{ textAlign: 'right' }}>
          <div className="mono" style={{ fontWeight: 500 }}>{fmt(row.amount)}</div>
          {txn && diff !== 0 && (
            <div style={{ fontSize: 11, color: 'var(--text-mute)' }}>
              registrada: <span className="mono">{fmt(txn.amount)}</span> ({diff > 0 ? '+' : ''}{fmt(diff)})
            </div>
          )}
        </div>
      </div>

      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 10, marginTop: 10, flexWrap: 'wrap' }}>
        <span style={{ fontSize: 12, color: 'var(--text-mute)' }}>
          {sub.via !== 'link' && (action === 'merge' || (action === 'import' && !txn))
            ? <>Recordaremos que “{row.merchant_key}” es {sub.name}.</>
            : txn ? `Ya existe el cobro automático del ${fmtDay(txn.date)}.` : 'No hay cobro registrado este mes.'}
        </span>
        <div className="choice">
          {txn ? (
            <>
              <button className={action === 'merge' ? 'on' : ''} onClick={() => onChange('merge')}>
                <RefreshCw size={12} /> Usar monto real
              </button>
              <button className={action === 'import' ? 'on' : ''} onClick={() => onChange('import')}>
                Es otro cobro · importar
              </button>
            </>
          ) : (
            <button className={action === 'import' ? 'on' : ''} onClick={() => onChange('import')}>
              Importar como {sub.name}
            </button>
          )}
          <button className={action === 'skip' ? 'on skip' : ''} onClick={() => onChange('skip')}>
            Ignorar
          </button>
        </div>
      </div>
    </div>
  );
}

function AlreadyImported({ rows }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="card flush imp-section">
      <button
        className="imp-section-head"
        onClick={() => setOpen(o => !o)}
        style={{ width: '100%', background: 'none', border: 'none', color: 'inherit', textAlign: 'left',
                 borderBottom: open ? '1px solid var(--border)' : 'none' }}
      >
        <div>
          <div className="imp-section-title">
            <span>✅</span> Ya importadas antes <span className="count">{rows.length}</span>
          </div>
          <div className="imp-section-desc">Vinieron en una importación anterior; no se vuelven a crear.</div>
        </div>
        {open ? <ChevronDown size={16} /> : <ChevronRight size={16} />}
      </button>
      {open && rows.map(r => (
        <div key={r.index} className="imp-row muted">
          <div className="date">{fmtDay(r.date)}</div>
          <div className="main"><div className="title">{r.description}</div></div>
          <div className="amount mono">{fmt(r.amount)}</div>
        </div>
      ))}
    </div>
  );
}
