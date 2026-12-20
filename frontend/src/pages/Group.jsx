/**
 * Group.jsx — /grupo: the people in your group and what each one can see.
 *
 *   "¿Quién puede ver mis datos?"  one switch per member — each person decides
 *                                  about THEIR OWN data (it can be one-way)
 *   Miembros                       roles; admins can reset a password or remove someone
 *   Invitar                        link + code (admins); others see who to ask
 */

import { useMemo, useState } from 'react';
import {
  Check, Copy, Crown, KeyRound, LoaderCircle, MoreHorizontal, Pencil, RefreshCw, ShieldCheck, UserMinus,
} from 'lucide-react';

import { useAuth } from '../context/authContext.js';
import {
  errorMessage, regenerateInviteCode, removeMember, renameHousehold, resetMemberPassword, setMemberRole, setShare,
} from '../api/client.js';
import Avatar from '../components/Avatar.jsx';
import Modal from '../components/Modal.jsx';

export default function Group() {
  const { me, setMe } = useAuth();
  const [error, setError] = useState(null);
  const isAdmin = me.user.role === 'admin';
  const others = me.members.filter(m => m.id !== me.user.id);

  // Wraps every group action: shows the person a clear message if it fails
  const run = async (action) => {
    setError(null);
    try {
      setMe(await action());
      return true;
    } catch (err) {
      setError(errorMessage(err));
      return false;
    }
  };

  return (
    <div style={{ maxWidth: 760 }}>
      <GroupHeader isAdmin={isAdmin} run={run} />

      {error && <div className="callout error" style={{ marginBottom: 18 }}>{error}</div>}

      {others.length === 0 ? (
        <AloneCard isAdmin={isAdmin} run={run} />
      ) : (
        <>
          <SharingCard others={others} run={run} />
          <MembersCard isAdmin={isAdmin} run={run} />
          <InviteCard isAdmin={isAdmin} run={run} />
        </>
      )}

      <HowItWorks />
    </div>
  );
}

// ── Header (group name, editable by admins) ──────────────────────────────────

function GroupHeader({ isAdmin, run }) {
  const { me } = useAuth();
  const [editing, setEditing] = useState(false);
  const [name, setName] = useState(me.household.name);

  const save = async (e) => {
    e.preventDefault();
    if (await run(() => renameHousehold(name.trim()))) setEditing(false);
  };

  return (
    <div className="topbar">
      <div style={{ flex: 1, minWidth: 0 }}>
        {editing ? (
          <form onSubmit={save} style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
            <input className="input" autoFocus value={name} maxLength={60} onChange={e => setName(e.target.value)}
                   style={{ fontSize: 20, fontWeight: 600, maxWidth: 360 }} />
            <button className="btn primary" disabled={!name.trim()}>Guardar</button>
            <button type="button" className="btn ghost" onClick={() => { setName(me.household.name); setEditing(false); }}>Cancelar</button>
          </form>
        ) : (
          <h1 className="page-title" style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            {me.household.name}
            {isAdmin && (
              <button className="btn icon ghost" onClick={() => setEditing(true)} aria-label="Cambiar nombre del grupo" style={{ padding: 6 }}>
                <Pencil size={15} />
              </button>
            )}
          </h1>
        )}
        <div className="page-sub">
          {me.members.length === 1 ? 'Solo tú, por ahora' : `${me.members.length} personas`}
        </div>
      </div>
    </div>
  );
}

// ── Who can see MY data ──────────────────────────────────────────────────────

function SharingCard({ others, run }) {
  const { me } = useAuth();
  const [busyId, setBusyId] = useState(null);

  const sharesWith = (viewerId) => me.shares.some(s => s.owner_id === me.user.id && s.viewer_id === viewerId);
  const sharesWithMe = others.filter(m => me.shares.some(s => s.owner_id === m.id && s.viewer_id === me.user.id));

  const toggle = async (member) => {
    setBusyId(member.id);
    await run(() => setShare(member.id, !sharesWith(member.id)));
    setBusyId(null);
  };

  return (
    <div className="card" style={{ marginBottom: 18 }}>
      <div className="card-head"><div className="card-title">¿Quién puede ver mis datos?</div></div>
      <p style={{ fontSize: 13, color: 'var(--text-dim)', marginTop: 0, lineHeight: 1.5 }}>
        Quien tenga acceso verá tus gastos, ingresos, presupuesto y deudas, y podrá verlos sumados con los suyos en la vista <strong>Grupo</strong>.
      </p>

      {others.map(m => {
        const on = sharesWith(m.id);
        return (
          <div key={m.id} className="member-row">
            <Avatar user={m} size="lg" />
            <div style={{ flex: 1, minWidth: 0 }}>
              <div style={{ fontWeight: 500 }}>{m.name}</div>
              <div style={{ fontSize: 12, color: 'var(--text-mute)' }}>
                {on ? 'Puede ver tu información' : 'No ve tu información'}
              </div>
            </div>
            <button
              className={`switch${on ? ' on' : ''}`}
              role="switch"
              aria-checked={on}
              aria-label={`${m.name} puede ver mis datos`}
              disabled={busyId === m.id}
              onClick={() => toggle(m)}
            >
              <span className="knob" />
            </button>
          </div>
        );
      })}

      <div className="callout" style={{ marginTop: 14 }}>
        <ShieldCheck size={16} style={{ color: 'var(--green)', flexShrink: 0, marginTop: 2 }} />
        <span>
          {sharesWithMe.length > 0
            ? <>Tú puedes ver los datos de <strong>{sharesWithMe.map(m => m.name).join(', ')}</strong>. Eso lo decide cada quien desde su cuenta.</>
            : 'Por ahora nadie te ha compartido sus datos. Cada persona lo decide desde su cuenta.'}
        </span>
      </div>
    </div>
  );
}

// ── Members (roles, admin actions) ───────────────────────────────────────────

function MembersCard({ isAdmin, run }) {
  const { me } = useAuth();
  const [removing, setRemoving] = useState(null);

  return (
    <div className="card" style={{ marginBottom: 18 }}>
      <div className="card-head"><div className="card-title">Miembros</div></div>
      {me.members.map(m => (
        <div key={m.id} className="member-row">
          <Avatar user={m} size="lg" />
          <div style={{ flex: 1, minWidth: 0 }}>
            <div style={{ fontWeight: 500, display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
              {m.name}
              {m.id === me.user.id && <span className="badge plain">Tú</span>}
              {m.role === 'admin' && <span className="badge similar"><Crown size={10} /> Administrador</span>}
            </div>
            <div style={{ fontSize: 12, color: 'var(--text-mute)' }}>
              @{m.username}
              {isAdmin && m.has_password === false && m.id !== me.user.id && ' · sin contraseña'}
            </div>
          </div>
          {isAdmin && m.id !== me.user.id && (
            <MemberActions member={m} run={run} onRemove={() => setRemoving(m)} />
          )}
        </div>
      ))}
      {!isAdmin && (
        <div style={{ fontSize: 12, color: 'var(--text-mute)', marginTop: 10 }}>
          Los administradores pueden invitar personas, cambiar roles y ayudar si alguien olvida su contraseña.
        </div>
      )}

      <RemoveMemberModal member={removing} run={run} onClose={() => setRemoving(null)} />
    </div>
  );
}

function MemberActions({ member, run, onRemove }) {
  const [open, setOpen] = useState(false);
  const act = async (fn) => { setOpen(false); await run(fn); };

  return (
    <div style={{ position: 'relative' }}>
      <button className="btn icon ghost" onClick={() => setOpen(o => !o)} aria-label={`Opciones para ${member.name}`}>
        <MoreHorizontal size={16} />
      </button>
      {open && (
        <>
          <div style={{ position: 'fixed', inset: 0, zIndex: 59 }} onClick={() => setOpen(false)} />
          <div className="menu-pop" style={{ position: 'absolute', right: 0, top: 'calc(100% + 4px)' }}>
            {member.role === 'admin' ? (
              <button onClick={() => act(() => setMemberRole(member.id, 'member'))}><Crown size={15} /> Quitar rol de administrador</button>
            ) : (
              <button onClick={() => act(() => setMemberRole(member.id, 'admin'))}><Crown size={15} /> Hacer administrador</button>
            )}
            {member.has_password && (
              <button onClick={() => window.confirm(`${member.name} podrá entrar sin contraseña y crear una nueva desde Mi cuenta. ¿Continuar?`)
                                     && act(() => resetMemberPassword(member.id))}>
                <KeyRound size={15} /> Restablecer contraseña
              </button>
            )}
            <button onClick={() => { setOpen(false); onRemove(); }} style={{ color: 'var(--red)' }}>
              <UserMinus size={15} /> Eliminar del grupo
            </button>
          </div>
        </>
      )}
    </div>
  );
}

function RemoveMemberModal({ member, run, onClose }) {
  const [typed, setTyped] = useState('');
  const [busy, setBusy] = useState(false);
  if (!member) return null;

  const confirm = async () => {
    setBusy(true);
    if (await run(() => removeMember(member.id))) { setTyped(''); onClose(); }
    setBusy(false);
  };

  return (
    <Modal open onClose={() => { setTyped(''); onClose(); }} title={`Eliminar a ${member.name}`}>
      <p style={{ color: 'var(--text-dim)', fontSize: 14, lineHeight: 1.6, marginTop: 0 }}>
        Se eliminará su cuenta y <strong>toda su información personal</strong>: transacciones, presupuesto,
        ingresos, deudas y suscripciones a su nombre. Lo compartido con el grupo se conserva.
        Esta acción no se puede deshacer.
      </p>
      <div className="field">
        <label className="field-label" htmlFor="rm-confirm">Escribe <strong>{member.name}</strong> para confirmar</label>
        <input id="rm-confirm" className="input" value={typed} onChange={e => setTyped(e.target.value)} autoFocus />
      </div>
      <div style={{ display: 'flex', gap: 10, justifyContent: 'flex-end' }}>
        <button className="btn ghost" onClick={() => { setTyped(''); onClose(); }}>Cancelar</button>
        <button className="btn" disabled={typed.trim() !== member.name || busy} onClick={confirm}
                style={{ color: '#fff', background: 'var(--red)', borderColor: 'var(--red)' }}>
          {busy && <LoaderCircle size={14} className="spin" />} Eliminar definitivamente
        </button>
      </div>
    </Modal>
  );
}

// ── Invite ───────────────────────────────────────────────────────────────────

function InviteCard({ isAdmin, run, compact = false }) {
  const { me } = useAuth();
  const [copied, setCopied] = useState(null);
  const code = me.household.invite_code;
  const link = useMemo(() => (code ? `${window.location.origin}/?invite=${code}` : ''), [code]);
  const admins = me.members.filter(m => m.role === 'admin').map(m => m.name);

  const copy = async (text, what) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(what);
      setTimeout(() => setCopied(null), 2000);
    } catch {
      window.prompt('Copia este texto:', text);
    }
  };

  if (!isAdmin) {
    return (
      <div className="card" style={{ marginBottom: 18 }}>
        <div className="card-head"><div className="card-title">Invitar a alguien</div></div>
        <p style={{ fontSize: 13, color: 'var(--text-dim)', margin: 0 }}>
          Pídele el enlace de invitación a {admins.length === 1 ? admins[0] : `un administrador (${admins.join(', ')})`}.
        </p>
      </div>
    );
  }

  return (
    <div className="card" style={{ marginBottom: 18 }}>
      {!compact && <div className="card-head"><div className="card-title">Invitar a alguien</div></div>}
      <p style={{ fontSize: 13, color: 'var(--text-dim)', marginTop: 0, lineHeight: 1.5 }}>
        Comparte este enlace con tu pareja o familia. Tendrán su propio usuario y decidirán qué comparten.
      </p>
      <div className="invite-code mono">{code}</div>
      <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginTop: 12 }}>
        <button className="btn primary" onClick={() => copy(link, 'link')}>
          {copied === 'link' ? <Check size={15} /> : <Copy size={15} />} {copied === 'link' ? '¡Enlace copiado!' : 'Copiar enlace'}
        </button>
        <button className="btn" onClick={() => copy(code, 'code')}>
          {copied === 'code' ? <Check size={15} /> : <Copy size={15} />} {copied === 'code' ? '¡Copiado!' : 'Copiar código'}
        </button>
        <button className="btn ghost" title="El código anterior dejará de funcionar"
                onClick={() => window.confirm('El código actual dejará de funcionar. ¿Generar uno nuevo?') && run(regenerateInviteCode)}>
          <RefreshCw size={15} /> Generar otro código
        </button>
      </div>
    </div>
  );
}

function AloneCard({ isAdmin, run }) {
  return (
    <div className="card" style={{ marginBottom: 18 }}>
      <div style={{ display: 'flex', gap: 14, alignItems: 'flex-start', marginBottom: 14 }}>
        <div style={{ fontSize: 30 }}>👋</div>
        <div>
          <div style={{ fontWeight: 600, fontSize: 16 }}>Por ahora estás solo en tu grupo</div>
          <div style={{ fontSize: 13, color: 'var(--text-dim)', marginTop: 4, lineHeight: 1.5 }}>
            Si llevas las finanzas con tu pareja o familia, invítalos. Cada uno tendrá su usuario y
            podrán ver los gastos de todos juntos — solo si cada quien lo permite.
          </div>
        </div>
      </div>
      <InviteCard isAdmin={isAdmin} run={run} compact />
    </div>
  );
}

function HowItWorks() {
  return (
    <div className="card" style={{ background: 'var(--bg-2)' }}>
      <div className="card-head"><div className="card-title">Cómo funciona el grupo</div></div>
      <ul className="how-list">
        <li><strong>Categorías:</strong> son del grupo; todos usan la misma lista y cada quien define su propio presupuesto.</li>
        <li><strong>Tus datos:</strong> transacciones, ingresos, presupuesto y deudas a tu nombre solo los ve quien tú autorices.</li>
        <li><strong>Lo compartido:</strong> una deuda, suscripción o gasto fijo marcado como “del grupo” lo ven todos los miembros.</li>
        <li><strong>Vista Grupo:</strong> suma tu información con la de quienes te comparten la suya.</li>
      </ul>
    </div>
  );
}
