/**
 * Account.jsx — /cuenta: name, avatar color and password of the signed-in person.
 */

import { useState } from 'react';
import { Check, KeyRound, LoaderCircle, LogOut, ShieldCheck } from 'lucide-react';

import { useAuth } from '../context/authContext.js';
import { changePassword, errorMessage, updateProfile } from '../api/client.js';
import Avatar from '../components/Avatar.jsx';

const COLORS = ['#6366f1', '#ec4899', '#14b8a6', '#f59e0b', '#8b5cf6', '#0ea5e9', '#ef4444', '#84cc16'];

export default function Account() {
  const { me, signOut } = useAuth();

  return (
    <div style={{ maxWidth: 640 }}>
      <div className="topbar">
        <div>
          <h1 className="page-title">Mi cuenta</h1>
          <div className="page-sub">Entras como <strong>@{me.user.username}</strong> · {me.household.name}</div>
        </div>
      </div>

      <ProfileCard />
      <PasswordCard />

      <div className="card" style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12, flexWrap: 'wrap' }}>
        <div>
          <div style={{ fontWeight: 600 }}>Cerrar sesión</div>
          <div style={{ fontSize: 13, color: 'var(--text-dim)', marginTop: 2 }}>Sal de tu cuenta en este dispositivo.</div>
        </div>
        <button className="btn" onClick={signOut} style={{ color: 'var(--red)' }}><LogOut size={15} /> Cerrar sesión</button>
      </div>
    </div>
  );
}

function ProfileCard() {
  const { me, setMe } = useAuth();
  const [name,  setName]  = useState(me.user.name);
  const [color, setColor] = useState(me.user.color);
  const [state, setState] = useState({ busy: false, saved: false, error: null });

  const dirty = name.trim() !== me.user.name || color !== me.user.color;

  const save = async (e) => {
    e.preventDefault();
    setState({ busy: true, saved: false, error: null });
    try {
      setMe(await updateProfile({ name: name.trim(), color }));
      setState({ busy: false, saved: true, error: null });
    } catch (err) {
      setState({ busy: false, saved: false, error: errorMessage(err) });
    }
  };

  return (
    <form className="card" style={{ marginBottom: 18 }} onSubmit={save}>
      <div className="card-head"><div className="card-title">Perfil</div></div>
      <div style={{ display: 'flex', alignItems: 'center', gap: 14, marginBottom: 18 }}>
        <Avatar user={{ ...me.user, color, avatar: (name.trim()[0] || '?').toUpperCase() }} size="lg" />
        <span style={{ fontSize: 13, color: 'var(--text-dim)' }}>Así te verán las demás personas de tu grupo.</span>
      </div>

      <div className="field">
        <label className="field-label" htmlFor="acc-name">Nombre</label>
        <input id="acc-name" className="input" value={name} maxLength={40} onChange={e => setName(e.target.value)} />
      </div>

      <div className="field">
        <span className="field-label">Color</span>
        <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
          {COLORS.map(c => (
            <button key={c} type="button" onClick={() => setColor(c)} aria-label={`Color ${c}`}
                    style={{
                      width: 30, height: 30, borderRadius: '50%', background: c, display: 'grid', placeItems: 'center',
                      border: color === c ? '2px solid var(--text)' : '2px solid transparent', color: '#fff',
                    }}>
              {color === c && <Check size={14} />}
            </button>
          ))}
        </div>
      </div>

      {state.error && <div className="callout error" style={{ marginBottom: 12 }}>{state.error}</div>}
      <div style={{ display: 'flex', alignItems: 'center', gap: 12, justifyContent: 'flex-end' }}>
        {state.saved && !dirty && <span style={{ fontSize: 13, color: 'var(--green)' }}>✓ Guardado</span>}
        <button className="btn primary" disabled={!dirty || !name.trim() || state.busy}>
          {state.busy && <LoaderCircle size={14} className="spin" />} Guardar cambios
        </button>
      </div>
    </form>
  );
}

function PasswordCard() {
  const { me, setMe } = useAuth();
  const hasPassword = me.user.has_password;
  const [current, setCurrent] = useState('');
  const [next,    setNext]    = useState('');
  const [confirm, setConfirm] = useState('');
  const [state,   setState]   = useState({ busy: false, done: null, error: null });

  const mismatch = confirm.length > 0 && next !== confirm;
  const tooShort = next.length > 0 && next.length < 6;
  const canSave = next.length >= 6 && next === confirm && (!hasPassword || current);

  const submit = async (newPassword) => {
    setState({ busy: true, done: null, error: null });
    try {
      setMe(await changePassword(current, newPassword));
      setCurrent(''); setNext(''); setConfirm('');
      setState({
        busy: false, error: null,
        done: newPassword ? 'Tu contraseña quedó guardada.' : 'Quitaste la contraseña de tu cuenta.',
      });
    } catch (err) {
      setState({ busy: false, done: null, error: errorMessage(err) });
    }
  };

  return (
    <form className="card" style={{ marginBottom: 18 }} onSubmit={e => { e.preventDefault(); submit(next); }}>
      <div className="card-head">
        <div className="card-title">Contraseña</div>
        {hasPassword
          ? <span className="badge rule"><ShieldCheck size={10} /> Protegida</span>
          : <span className="badge warn"><KeyRound size={10} /> Sin contraseña</span>}
      </div>
      <p style={{ fontSize: 13, color: 'var(--text-dim)', marginTop: 0, lineHeight: 1.5 }}>
        {hasPassword
          ? 'Para cambiarla, escribe primero la actual.'
          : 'Hoy cualquiera que conozca tu usuario puede entrar a tu cuenta. Crea una contraseña para protegerla.'}
      </p>

      {hasPassword && (
        <div className="field">
          <label className="field-label" htmlFor="pw-current">Contraseña actual</label>
          <input id="pw-current" className="input" type="password" autoComplete="current-password"
                 value={current} onChange={e => setCurrent(e.target.value)} />
        </div>
      )}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: 12 }}>
        <div className="field">
          <label className="field-label" htmlFor="pw-new">{hasPassword ? 'Nueva contraseña' : 'Contraseña'}</label>
          <input id="pw-new" className="input" type="password" autoComplete="new-password"
                 value={next} onChange={e => setNext(e.target.value)} />
          {tooShort && <div className="field-hint" style={{ color: 'var(--amber)' }}>Usa al menos 6 caracteres.</div>}
        </div>
        <div className="field">
          <label className="field-label" htmlFor="pw-confirm">Repítela</label>
          <input id="pw-confirm" className="input" type="password" autoComplete="new-password"
                 value={confirm} onChange={e => setConfirm(e.target.value)} />
          {mismatch && <div className="field-hint" style={{ color: 'var(--amber)' }}>No coinciden.</div>}
        </div>
      </div>

      {state.error && <div className="callout error" style={{ marginBottom: 12 }}>{state.error}</div>}
      {state.done && <div className="callout" style={{ marginBottom: 12, borderColor: 'rgba(52,211,153,0.35)' }}>✓ {state.done}</div>}

      <div style={{ display: 'flex', gap: 10, justifyContent: 'space-between', flexWrap: 'wrap' }}>
        {hasPassword ? (
          <button type="button" className="btn ghost" disabled={!current || state.busy}
                  title="Escribe tu contraseña actual para poder quitarla"
                  onClick={() => window.confirm('Sin contraseña, cualquiera que conozca tu usuario podrá entrar. ¿Quitarla?') && submit(null)}>
            Quitar contraseña
          </button>
        ) : <span />}
        <button className="btn primary" disabled={!canSave || state.busy}>
          {state.busy && <LoaderCircle size={14} className="spin" />}
          {hasPassword ? 'Cambiar contraseña' : 'Crear contraseña'}
        </button>
      </div>
    </form>
  );
}
