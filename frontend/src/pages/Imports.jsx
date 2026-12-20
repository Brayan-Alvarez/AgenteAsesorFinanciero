/**
 * Imports.jsx — "Extractos": every bank statement imported, per user.
 *
 * Each card shows the statement (bank, card, period), how many transactions it
 * created and how many are still "por categorizar". Click → ImportDetail.
 * "Importar extracto" → ImportWizard.
 */

import { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { CircleCheck, FileUp, Tag } from 'lucide-react';

import { useAppContext } from '../context/AppContext.jsx';
import { getImports } from '../api/client.js';
import { fmt } from '../utils/format.js';
import { fmtDayYear, fmtRange } from '../utils/importFormat.js';
import Avatar from '../components/Avatar.jsx';
import UserToggle from '../components/UserToggle.jsx';

export default function Imports() {
  const { getUser } = useAppContext();
  const navigate = useNavigate();

  const [userFilter, setUserFilter] = useState('all');
  const [imports,    setImports]    = useState(null);   // null = loading
  const [error,      setError]      = useState(null);

  useEffect(() => {
    getImports()
      .then(setImports)
      .catch(err => {
        console.error('Failed to load imports:', err);
        setError('No pudimos cargar los extractos. Si es la primera vez, revisa que la migración '
          + '013_statement_imports.sql se haya ejecutado en Supabase.');
        setImports([]);
      });
  }, []);

  const visible = useMemo(
    () => (imports ?? []).filter(i => userFilter === 'all' || i.user_id === userFilter),
    [imports, userFilter],
  );
  const pendingTotal = visible.reduce((s, i) => s + (i.pending_count ?? 0), 0);

  return (
    <div>
      <div className="topbar">
        <div>
          <h1 className="page-title">Extractos</h1>
          <div className="page-sub">Importa el extracto de tu tarjeta y solo te queda nombrar y categorizar</div>
        </div>
        <div style={{ display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap' }}>
          <UserToggle value={userFilter} onChange={setUserFilter} />
          <button className="btn primary" onClick={() => navigate('/extractos/nuevo')}>
            <FileUp size={16} /> Importar extracto
          </button>
        </div>
      </div>

      {error && <div className="callout error" style={{ marginBottom: 18 }}>{error}</div>}

      {pendingTotal > 0 && (
        <div className="callout warn" style={{ marginBottom: 18, alignItems: 'center' }}>
          <Tag size={16} style={{ color: 'var(--amber)', flexShrink: 0 }} />
          <span>
            Tienes <strong>{pendingTotal}</strong> transacci{pendingTotal === 1 ? 'ón' : 'ones'} por
            categorizar. Entra a cada extracto para revisarlas.
          </span>
        </div>
      )}

      {imports === null ? (
        <div className="card" style={{ textAlign: 'center', color: 'var(--text-dim)', padding: 48 }}>
          Cargando extractos…
        </div>
      ) : visible.length === 0 ? (
        <EmptyState onImport={() => navigate('/extractos/nuevo')} />
      ) : (
        <div className="grid grid-3">
          {visible.map(imp => (
            <ImportCard
              key={imp.id}
              imp={imp}
              user={getUser(imp.user_id) ?? imp.users}
              onOpen={() => navigate(`/extractos/${imp.id}`)}
            />
          ))}
        </div>
      )}
    </div>
  );
}

function ImportCard({ imp, user, onOpen }) {
  const total    = imp.txn_count ?? 0;
  const pending  = imp.pending_count ?? 0;
  const reviewed = total - pending;
  const pct      = total ? Math.round((reviewed / total) * 100) : 100;

  return (
    <div className="card import-card" onClick={onOpen} role="button" tabIndex={0}
         onKeyDown={e => e.key === 'Enter' && onOpen()}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 12, marginBottom: 14 }}>
        <div style={{
          width: 40, height: 40, borderRadius: 11, display: 'grid', placeItems: 'center',
          background: 'var(--primary-soft)', fontSize: 19, flexShrink: 0,
        }}>💳</div>
        <div style={{ flex: 1, minWidth: 0 }}>
          <div style={{ fontWeight: 600 }}>
            {imp.bank}{imp.card_last4 && <span className="mono" style={{ color: 'var(--text-dim)' }}> ····{imp.card_last4}</span>}
          </div>
          <div style={{ fontSize: 12, color: 'var(--text-mute)', marginTop: 2 }}>
            {fmtRange(imp.date_from, imp.date_to)}
          </div>
        </div>
        <Avatar user={user} size="lg" />
      </div>

      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 13, marginBottom: 8 }}>
        <span style={{ color: 'var(--text-dim)' }}>{total} transacciones</span>
        <span className="mono" style={{ fontWeight: 500 }}>{fmt(imp.total_amount ?? 0)}</span>
      </div>

      <div className="bar" style={{ marginBottom: 12 }}>
        <div className="bar-fill" style={{ width: `${pct}%`, background: pending ? 'var(--amber)' : 'var(--green)' }} />
      </div>

      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
        {pending > 0 ? (
          <span className="badge warn"><Tag size={10} /> {pending} por categorizar</span>
        ) : (
          <span className="badge rule"><CircleCheck size={10} /> Todo categorizado</span>
        )}
        <span style={{ fontSize: 11, color: 'var(--text-mute)' }}>
          Importado el {fmtDayYear(imp.created_at)}
        </span>
      </div>
    </div>
  );
}

function EmptyState({ onImport }) {
  return (
    <div className="card" style={{ textAlign: 'center', padding: '56px 24px' }}>
      <div style={{ fontSize: 40, marginBottom: 12 }}>📄</div>
      <div style={{ fontSize: 17, fontWeight: 600 }}>Aún no has importado extractos</div>
      <div style={{ color: 'var(--text-dim)', fontSize: 14, margin: '8px auto 22px', maxWidth: 440, lineHeight: 1.6 }}>
        Sube el PDF del extracto de tu tarjeta: tomamos fechas y montos, te avisamos de lo que ya
        registraste a mano y te sugerimos nombre y categoría para cada compra.
      </div>
      <button className="btn primary" onClick={onImport}>
        <FileUp size={16} /> Importar mi primer extracto
      </button>
    </div>
  );
}
