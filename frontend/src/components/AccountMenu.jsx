/**
 * AccountMenu.jsx — Who's signed in + quick access to account, group and sign out.
 *
 * variant="sidebar"  full row (avatar, name, group) at the bottom of the sidebar
 * variant="compact"  just the avatar, for the mobile header
 */

import { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ChevronUp, LogOut, UserRound, Users } from 'lucide-react';

import { useAuth } from '../context/authContext.js';
import Avatar from './Avatar.jsx';

export default function AccountMenu({ variant = 'sidebar' }) {
  const { me, signOut } = useAuth();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const ref = useRef();

  // Close when clicking anywhere else
  useEffect(() => {
    if (!open) return undefined;
    const onDown = (e) => { if (!ref.current?.contains(e.target)) setOpen(false); };
    document.addEventListener('mousedown', onDown);
    return () => document.removeEventListener('mousedown', onDown);
  }, [open]);

  const go = (path) => { setOpen(false); navigate(path); };
  const user = me.user;
  const compact = variant === 'compact';

  return (
    <div ref={ref} style={{ position: 'relative' }}>
      {compact ? (
        <button className="btn icon ghost" onClick={() => setOpen(o => !o)} aria-label="Mi cuenta" style={{ padding: 4 }}>
          <Avatar user={user} size="lg" />
        </button>
      ) : (
        <button className="account-btn" onClick={() => setOpen(o => !o)} aria-expanded={open}>
          <Avatar user={user} size="lg" />
          <span style={{ flex: 1, minWidth: 0 }}>
            <span style={{ display: 'block', fontWeight: 500, fontSize: 14 }}>{user.name}</span>
            <span style={{ display: 'block', fontSize: 11, color: 'var(--text-mute)', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
              {me.household.name}
            </span>
          </span>
          <ChevronUp size={15} style={{ color: 'var(--text-mute)', transform: open ? 'none' : 'rotate(180deg)', transition: 'transform 0.15s' }} />
        </button>
      )}

      {open && (
        <div className="menu-pop" role="menu" style={compact
          ? { position: 'absolute', top: 'calc(100% + 6px)', right: 0 }
          : { position: 'absolute', bottom: 'calc(100% + 6px)', left: 0, right: 0 }}>
          <div style={{ padding: '8px 10px 10px', borderBottom: '1px solid var(--border)', marginBottom: 4 }}>
            <div style={{ fontWeight: 600, fontSize: 13 }}>{user.name}</div>
            <div style={{ fontSize: 12, color: 'var(--text-mute)' }}>@{user.username}</div>
          </div>
          <button role="menuitem" onClick={() => go('/cuenta')}><UserRound size={15} /> Mi cuenta</button>
          <button role="menuitem" onClick={() => go('/grupo')}><Users size={15} /> Mi grupo</button>
          <button role="menuitem" onClick={signOut} style={{ color: 'var(--red)' }}><LogOut size={15} /> Cerrar sesión</button>
        </div>
      )}
    </div>
  );
}
