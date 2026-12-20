/**
 * UploadStep.jsx — Step 1 of the import wizard: pick the user + drop the PDF.
 *
 * Calls POST /api/imports/parse. If the backend answers "password_required"
 * the password field appears and the user just retries — no need to re-pick
 * the file.
 */

import { useEffect, useRef, useState } from 'react';
import { FileText, FileUp, LoaderCircle, Lock, ShieldCheck, X } from 'lucide-react';

import { useAppContext } from '../../context/AppContext.jsx';
import { parseStatement } from '../../api/client.js';
import Avatar from '../Avatar.jsx';

// Shown one after another while the backend works (parsing + AI can take a few seconds)
const LOADING_STEPS = [
  'Leyendo el PDF…',
  'Buscando transacciones que ya registraste…',
  'Revisando tus suscripciones…',
  'Sugiriendo nombres y categorías…',
];

export default function UploadStep({ onParsed }) {
  const { users, userFilter } = useAppContext();
  const inputRef = useRef();

  const [userId,       setUserId]       = useState(userFilter !== 'all' ? userFilter : null);
  const [file,         setFile]         = useState(null);
  const [dragOver,     setDragOver]     = useState(false);
  const [password,     setPassword]     = useState('');
  const [needsPassword, setNeedsPassword] = useState(false);
  const [loading,      setLoading]      = useState(false);
  const [loadingStep,  setLoadingStep]  = useState(0);
  const [error,        setError]        = useState(null);

  // Cycle the loading messages while waiting
  useEffect(() => {
    if (!loading) return undefined;
    const timer = setInterval(() => setLoadingStep(s => Math.min(s + 1, LOADING_STEPS.length - 1)), 1600);
    return () => clearInterval(timer);
  }, [loading]);

  const pickFile = (f) => {
    if (!f) return;
    if (!f.name.toLowerCase().endsWith('.pdf')) {
      setError('El extracto debe ser un archivo PDF.');
      return;
    }
    setFile(f);
    setError(null);
    setNeedsPassword(false);
    setPassword('');
  };

  const analyze = async () => {
    setLoading(true);
    setLoadingStep(0);
    setError(null);
    try {
      const preview = await parseStatement(file, userId, needsPassword ? password : null);
      onParsed(preview);
    } catch (err) {
      const detail = err.response?.data?.detail;
      if (detail?.code === 'password_required') {
        setNeedsPassword(true);
        setError(password ? 'La contraseña no es correcta. Inténtalo de nuevo.' : null);
      } else {
        setError(detail?.message ?? 'No pudimos procesar el extracto. Revisa tu conexión e inténtalo de nuevo.');
      }
    } finally {
      setLoading(false);
    }
  };

  const canAnalyze = userId && file && (!needsPassword || password) && !loading;

  return (
    <div className="card" style={{ maxWidth: 620 }}>
      {/* 1. Who */}
      <div className="field" style={{ marginBottom: 22 }}>
        <label className="field-label">¿De quién es este extracto?</label>
        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
          {users.map(u => (
            <button
              key={u.id}
              type="button"
              className="btn"
              onClick={() => setUserId(u.id)}
              disabled={loading}
              style={{
                flex: '1 1 140px', justifyContent: 'center',
                background: userId === u.id ? 'var(--surface-2)' : 'var(--bg-2)',
                borderColor: userId === u.id ? u.color : 'var(--border)',
              }}
            >
              <Avatar user={u} /> {u.name}
            </button>
          ))}
        </div>
      </div>

      {/* 2. File */}
      <div className="field">
        <label className="field-label">Extracto en PDF</label>
        {file ? (
          <div className="file-chip">
            <FileText size={20} style={{ color: 'var(--primary)', flexShrink: 0 }} />
            <div style={{ flex: 1, minWidth: 0 }}>
              <div style={{ fontWeight: 500, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                {file.name}
              </div>
              <div style={{ fontSize: 12, color: 'var(--text-mute)' }}>{Math.max(1, Math.round(file.size / 1024))} KB</div>
            </div>
            {!loading && (
              <button className="btn icon ghost" onClick={() => setFile(null)} aria-label="Quitar archivo">
                <X size={15} />
              </button>
            )}
          </div>
        ) : (
          <div
            className={`dropzone${dragOver ? ' over' : ''}`}
            onClick={() => inputRef.current?.click()}
            onDragOver={e => { e.preventDefault(); setDragOver(true); }}
            onDragLeave={() => setDragOver(false)}
            onDrop={e => { e.preventDefault(); setDragOver(false); pickFile(e.dataTransfer.files?.[0]); }}
          >
            <div className="dz-icon"><FileUp size={22} /></div>
            <div className="dz-title">Arrastra el PDF aquí o haz clic para elegirlo</div>
            <div className="dz-sub">Por ahora: tarjeta de crédito Davivienda</div>
          </div>
        )}
        <input
          ref={inputRef}
          type="file"
          accept="application/pdf,.pdf"
          hidden
          onChange={e => { pickFile(e.target.files?.[0]); e.target.value = ''; }}
        />
      </div>

      {/* 3. Password — only when the PDF turned out to be encrypted */}
      {needsPassword && (
        <div className="field">
          <label className="field-label" style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
            <Lock size={12} /> Este PDF tiene contraseña
          </label>
          <input
            className="input"
            type="password"
            autoFocus
            value={password}
            onChange={e => setPassword(e.target.value)}
            onKeyDown={e => e.key === 'Enter' && canAnalyze && analyze()}
            placeholder="Normalmente es tu número de documento"
          />
        </div>
      )}

      {error && <div className="callout error" style={{ marginBottom: 14 }}>{error}</div>}

      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12, marginTop: 20, flexWrap: 'wrap' }}>
        <span style={{ fontSize: 12, color: 'var(--text-mute)', display: 'flex', alignItems: 'center', gap: 6 }}>
          <ShieldCheck size={14} /> El archivo se lee en memoria y no se guarda
        </span>
        <button className="btn primary" onClick={analyze} disabled={!canAnalyze} style={{ opacity: canAnalyze || loading ? 1 : 0.5 }}>
          {loading
            ? <><LoaderCircle size={15} className="spin" /> {LOADING_STEPS[loadingStep]}</>
            : 'Analizar extracto'}
        </button>
      </div>
      {!userId && file && (
        <div style={{ fontSize: 12, color: 'var(--amber)', textAlign: 'right', marginTop: 8 }}>
          Elige primero de quién es el extracto
        </div>
      )}
    </div>
  );
}
