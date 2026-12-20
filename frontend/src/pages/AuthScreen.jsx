/**
 * AuthScreen.jsx — Sign in / create an account. Shown whenever there's no session.
 *
 * Modes:
 *   login   usuario + contraseña (vacía para cuentas sin contraseña)
 *   choose  "Empezar mi propio espacio" vs "Unirme a un grupo"
 *   create  new account + new group (the person becomes its administrator)
 *   join    new account inside an existing group, with its invite code
 *
 * An invite link (…/?invite=CODIGO) opens directly in "join" with the code filled in.
 */

import { useState } from 'react';
import { ArrowLeft, Eye, EyeOff, LoaderCircle, LogIn, ShieldCheck, Users, UserPlus } from 'lucide-react';

import { useAuth } from '../context/authContext.js';
import { errorMessage } from '../api/client.js';

const inviteFromUrl = () => {
  try { return new URLSearchParams(window.location.search).get('invite') || ''; } catch { return ''; }
};

// "José Pérez" → "joseperez" — a sensible default the person can still edit
const suggestUsername = (name) =>
  name.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().replace(/[^a-z0-9]/g, '').slice(0, 30);

export default function AuthScreen() {
  const initialInvite = inviteFromUrl();
  const [mode, setMode] = useState(initialInvite ? 'join' : 'login');

  return (
    <div className="auth-page">
      <aside className="auth-hero">
        <div className="brand" style={{ padding: 0 }}>
          <div className="brand-mark">$</div>
          <div className="brand-name" style={{ fontSize: 18 }}>Finanzas</div>
        </div>
        <h1>Tus finanzas claras,<br />solo o en familia.</h1>
        <ul>
          <li>📊 Mira en qué se va tu dinero y cómo terminará el mes.</li>
          <li>👥 Comparte con tu pareja o familia solo lo que quieras compartir.</li>
          <li>🤖 Pregúntale a tu asesor con IA si puedes darte ese gusto.</li>
        </ul>
      </aside>

      <main className="auth-main">
        <div className="auth-card">
          {mode === 'login'  && <LoginForm onSignUp={() => setMode('choose')} />}
          {mode === 'choose' && <ChooseStart onPick={setMode} onBack={() => setMode('login')} />}
          {(mode === 'create' || mode === 'join') && (
            <SignUpForm
              joining={mode === 'join'}
              initialInvite={initialInvite}
              onBack={() => setMode('choose')}
            />
          )}
        </div>
      </main>
    </div>
  );
}

// ── Sign in ──────────────────────────────────────────────────────────────────

function LoginForm({ onSignUp }) {
  const { signIn, notice } = useAuth();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [busy,     setBusy]     = useState(false);
  const [error,    setError]    = useState(null);

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await signIn(username.trim(), password);
    } catch (err) {
      setError(errorMessage(err));
      setBusy(false);
    }
  };

  return (
    <form onSubmit={submit}>
      <h2 className="auth-title">Hola de nuevo 👋</h2>
      <p className="auth-sub">Ingresa a tu cuenta para ver tus finanzas.</p>

      {notice && <div className="callout warn" style={{ marginBottom: 16 }}>{notice}</div>}

      <div className="field">
        <label className="field-label" htmlFor="login-user">Usuario</label>
        <input id="login-user" className="input" autoFocus autoComplete="username"
               autoCapitalize="none" value={username} onChange={e => setUsername(e.target.value)} />
      </div>
      <div className="field">
        <label className="field-label" htmlFor="login-pass">Contraseña</label>
        <PasswordInput id="login-pass" value={password} onChange={setPassword} autoComplete="current-password" />
        <div className="field-hint">Si tu cuenta no tiene contraseña, déjala vacía.</div>
      </div>

      {error && <div className="callout error" style={{ marginBottom: 14 }}>{error}</div>}

      <button className="btn primary auth-submit" disabled={busy || !username.trim()}>
        {busy ? <LoaderCircle size={16} className="spin" /> : <LogIn size={16} />} Entrar
      </button>

      <div className="auth-switch">
        ¿Primera vez aquí? <button type="button" className="link-btn" onClick={onSignUp}>Crea una cuenta</button>
      </div>
    </form>
  );
}

// ── Choose how to start ──────────────────────────────────────────────────────

function ChooseStart({ onPick, onBack }) {
  return (
    <div>
      <BackButton onClick={onBack} label="Ya tengo cuenta" />
      <h2 className="auth-title">¿Cómo quieres empezar?</h2>
      <p className="auth-sub">Puedes cambiar esto después: invitar a alguien o unirte a otro grupo.</p>

      <button className="option-card" onClick={() => onPick('create')}>
        <span className="option-icon"><UserPlus size={20} /></span>
        <span>
          <span className="option-title">Empezar mi propio espacio</span>
          <span className="option-desc">Lleva tus finanzas solo, o crea un grupo e invita a tu pareja o familia más adelante.</span>
        </span>
      </button>

      <button className="option-card" onClick={() => onPick('join')}>
        <span className="option-icon"><Users size={20} /></span>
        <span>
          <span className="option-title">Unirme a un grupo</span>
          <span className="option-desc">Alguien de tu familia ya usa la app y te compartió un código de invitación.</span>
        </span>
      </button>
    </div>
  );
}

// ── Create account ───────────────────────────────────────────────────────────

function SignUpForm({ joining, initialInvite, onBack }) {
  const { signUp } = useAuth();
  const [name,          setName]          = useState('');
  const [username,      setUsername]      = useState('');
  const [usernameEdited, setUsernameEdited] = useState(false);
  const [password,      setPassword]      = useState('');
  const [groupName,     setGroupName]     = useState('');
  const [inviteCode,    setInviteCode]    = useState(initialInvite);
  const [busy,          setBusy]          = useState(false);
  const [error,         setError]         = useState(null);

  const onName = (value) => {
    setName(value);
    if (!usernameEdited) setUsername(suggestUsername(value));
  };

  const shortPassword = password.length > 0 && password.length < 6;
  const canSubmit = name.trim() && username.length >= 3 && !shortPassword && (!joining || inviteCode.trim());

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await signUp({
        name: name.trim(),
        username,
        password: password || null,
        invite_code: joining ? inviteCode.trim().toUpperCase() : null,
        household_name: joining ? null : groupName.trim() || null,
      });
    } catch (err) {
      setError(errorMessage(err));
      setBusy(false);
    }
  };

  return (
    <form onSubmit={submit}>
      <BackButton onClick={onBack} label="Atrás" />
      <h2 className="auth-title">{joining ? 'Unirme a un grupo' : 'Crea tu cuenta'}</h2>
      <p className="auth-sub">
        {joining
          ? 'Tendrás tu propio usuario dentro del grupo.'
          : 'En un minuto tendrás tu espacio listo, con categorías para empezar.'}
      </p>

      {joining && (
        <div className="field">
          <label className="field-label" htmlFor="su-invite">Código de invitación</label>
          <input id="su-invite" className="input mono" value={inviteCode} maxLength={20}
                 onChange={e => setInviteCode(e.target.value.toUpperCase())} placeholder="Ej. K7P2MWQX" />
        </div>
      )}

      <div className="field">
        <label className="field-label" htmlFor="su-name">¿Cómo te llamamos?</label>
        <input id="su-name" className="input" autoFocus={!joining || !!initialInvite} value={name}
               maxLength={40} onChange={e => onName(e.target.value)} placeholder="Tu nombre" />
      </div>

      <div className="field">
        <label className="field-label" htmlFor="su-user">Usuario para entrar</label>
        <input id="su-user" className="input" autoCapitalize="none" autoComplete="username" value={username}
               maxLength={30}
               onChange={e => { setUsernameEdited(true); setUsername(e.target.value.toLowerCase().replace(/[^a-z0-9._-]/g, '')); }} />
        <div className="field-hint">Letras minúsculas, números, punto o guion. Mínimo 3 caracteres.</div>
      </div>

      <div className="field">
        <label className="field-label" htmlFor="su-pass">
          Contraseña <span style={{ color: 'var(--text-mute)', fontWeight: 400 }}>(recomendada)</span>
        </label>
        <PasswordInput id="su-pass" value={password} onChange={setPassword} autoComplete="new-password" />
        <div className="field-hint" style={shortPassword ? { color: 'var(--amber)' } : undefined}>
          {shortPassword
            ? 'Usa al menos 6 caracteres.'
            : 'Sin contraseña, cualquiera que conozca tu usuario podrá entrar. Puedes crearla después.'}
        </div>
      </div>

      {!joining && (
        <div className="field">
          <label className="field-label" htmlFor="su-group">
            Nombre de tu espacio <span style={{ color: 'var(--text-mute)', fontWeight: 400 }}>(opcional)</span>
          </label>
          <input id="su-group" className="input" value={groupName} maxLength={60}
                 onChange={e => setGroupName(e.target.value)}
                 placeholder={`Finanzas de ${name.trim() || 'mi hogar'}`} />
        </div>
      )}

      {joining && (
        <div className="callout" style={{ marginBottom: 14, alignItems: 'flex-start' }}>
          <ShieldCheck size={16} style={{ color: 'var(--green)', flexShrink: 0, marginTop: 2 }} />
          <span>Nadie del grupo verá tus gastos hasta que tú lo permitas desde <strong>Mi grupo</strong>.</span>
        </div>
      )}

      {error && <div className="callout error" style={{ marginBottom: 14 }}>{error}</div>}

      <button className="btn primary auth-submit" disabled={busy || !canSubmit}>
        {busy && <LoaderCircle size={16} className="spin" />}
        {joining ? 'Unirme al grupo' : 'Crear mi cuenta'}
      </button>
    </form>
  );
}

// ── Small pieces ─────────────────────────────────────────────────────────────

function PasswordInput({ id, value, onChange, autoComplete }) {
  const [visible, setVisible] = useState(false);
  return (
    <div style={{ position: 'relative' }}>
      <input id={id} className="input" type={visible ? 'text' : 'password'} value={value}
             autoComplete={autoComplete} onChange={e => onChange(e.target.value)} style={{ paddingRight: 42 }} />
      <button type="button" className="btn icon ghost" onClick={() => setVisible(v => !v)}
              aria-label={visible ? 'Ocultar contraseña' : 'Mostrar contraseña'}
              style={{ position: 'absolute', right: 4, top: '50%', transform: 'translateY(-50%)', padding: 6 }}>
        {visible ? <EyeOff size={15} /> : <Eye size={15} />}
      </button>
    </div>
  );
}

function BackButton({ onClick, label }) {
  return (
    <button type="button" className="card-action" onClick={onClick}
            style={{ display: 'inline-flex', alignItems: 'center', gap: 4, marginBottom: 14 }}>
      <ArrowLeft size={13} /> {label}
    </button>
  );
}
