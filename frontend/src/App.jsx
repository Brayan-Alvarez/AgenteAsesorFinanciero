/**
 * App.jsx — Shell with sidebar (desktop) and bottom nav (mobile).
 *
 * Routes:
 *   /               → Dashboard
 *   /transacciones  → Transactions list
 *   /presupuesto    → Budget (by category or by month)
 *   /recomendaciones→ AI Recommendations
 *   /chat           → Conversational agent
 *   /extractos      → Imported bank statements (list · /nuevo wizard · /:id detail)
 *   /grupo          → Group: members, invitations, who sees whose data
 *   /cuenta         → My account: name, color, password
 *
 * Nothing below renders without a session: <AuthGate> shows the sign-in screen
 * until the person signs in, and remounts the whole app when the user changes.
 */

import { useEffect, useState } from 'react';
import { BrowserRouter, NavLink, Route, Routes, useLocation, useNavigate } from 'react-router-dom';
import {
  BotMessageSquare,
  FileUp,
  Home,
  KeyRound,
  LayoutList,
  LoaderCircle,
  Plus,
  Sparkles,
  Users,
  Wallet,
  X,
} from 'lucide-react';

import { AppProvider, useAppContext } from './context/AppContext.jsx';
import AuthProvider from './context/AuthProvider.jsx';
import { useAuth } from './context/authContext.js';
import { errorMessage } from './api/client.js';
import AccountMenu from './components/AccountMenu.jsx';
import TutorialHost from './components/tutorial/TutorialHost.jsx';
import Avatar from './components/Avatar.jsx';
import Modal from './components/Modal.jsx';
import TxnForm from './components/TxnForm.jsx';

import Dashboard       from './pages/Dashboard.jsx';
import Transactions    from './pages/Transactions.jsx';
import Budget          from './pages/Budget.jsx';
import Recommendations from './pages/Recommendations.jsx';
import Chat            from './pages/Chat.jsx';
import Imports         from './pages/Imports.jsx';
import ImportWizard    from './pages/ImportWizard.jsx';
import ImportDetail    from './pages/ImportDetail.jsx';
import AuthScreen      from './pages/AuthScreen.jsx';
import Account         from './pages/Account.jsx';
import Group           from './pages/Group.jsx';

// ---------------------------------------------------------------------------
// Nav items definition
// ---------------------------------------------------------------------------

const NAV = [
  { to: '/',                end: true,  label: 'Inicio',        icon: Home          },
  { to: '/transacciones',   end: false, label: 'Transacciones', icon: LayoutList    },
  { to: '/presupuesto',     end: false, label: 'Presupuesto',   icon: Wallet        },
  { to: '/extractos',       end: false, label: 'Extractos',     icon: FileUp        },
  { to: '/grupo',           end: false, label: 'Mi grupo',      icon: Users         },
  { to: '/recomendaciones', end: false, label: 'IA Insights',   icon: Sparkles      },
  { to: '/chat',            end: false, label: 'Asesor IA',     icon: BotMessageSquare },
];

// ---------------------------------------------------------------------------
// Sidebar
// ---------------------------------------------------------------------------

function Sidebar() {
  const { users } = useAppContext();
  const { me } = useAuth();

  return (
    <aside className="sidebar">
      {/* Brand */}
      <div className="brand">
        <div className="brand-mark">$</div>
        <div style={{ minWidth: 0 }}>
          <div className="brand-name">Finanzas</div>
          <div className="brand-sub" style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
            {me.household.name}
          </div>
        </div>
      </div>

      {/* Navigation */}
      {NAV.map(({ to, end, label, icon: Icon }) => (
        <NavLink
          key={to}
          to={to}
          end={end}
          className={({ isActive }) => `nav-item${isActive ? ' active' : ''}`}
        >
          <span className="ico"><Icon size={17} strokeWidth={1.8} /></span>
          {label}
        </NavLink>
      ))}

      {/* Whose data appears in the "Grupo" view */}
      {users.length > 1 && (
        <>
          <div className="nav-divider" />
          <div style={{ padding: '4px 10px' }}>
            <div style={{ fontSize: 11, color: 'var(--text-mute)', textTransform: 'uppercase', letterSpacing: '0.06em', marginBottom: 10 }}>
              Ves los datos de
            </div>
            {users.map(u => (
              <div key={u.id} style={{ display: 'flex', alignItems: 'center', gap: 10, padding: '5px 0' }}>
                <Avatar user={u} />
                <span style={{ fontSize: 13, color: 'var(--text-dim)' }}>
                  {u.name}{u.id === me.user.id && ' (tú)'}
                </span>
              </div>
            ))}
          </div>
        </>
      )}

      <div className="sidebar-foot">
        <AccountMenu />
      </div>
    </aside>
  );
}

// ---------------------------------------------------------------------------
// Bottom nav (mobile)
// ---------------------------------------------------------------------------

function BottomNav({ onNewTxn }) {
  const location  = useLocation();
  const navigate  = useNavigate();
  const [showAiMenu, setShowAiMenu] = useState(false);

  const isActive  = (to, end) => end ? location.pathname === to : location.pathname.startsWith(to);
  const isAiRoute = isActive('/recomendaciones') || isActive('/chat');

  const go = (to) => { navigate(to); setShowAiMenu(false); };

  return (
    <nav className="bottom-nav">
      <button className={isActive('/', true) ? 'active' : ''} onClick={() => go('/')}>
        <span className="ico"><Home size={22} strokeWidth={1.8} /></span>
        Inicio
      </button>

      <button className={isActive('/transacciones') ? 'active' : ''} onClick={() => go('/transacciones')}>
        <span className="ico"><LayoutList size={22} strokeWidth={1.8} /></span>
        Movs
      </button>

      <button className="fab" onClick={onNewTxn} aria-label="Nueva transacción">
        <Plus size={22} />
      </button>

      <button className={isActive('/presupuesto') ? 'active' : ''} onClick={() => go('/presupuesto')}>
        <span className="ico"><Wallet size={22} strokeWidth={1.8} /></span>
        Presup.
      </button>

      {/* IA slot — tap opens a mini-menu with both AI pages */}
      <div style={{ flex: 1, position: 'relative', display: 'flex' }}>

        {/* Backdrop to close on outside tap */}
        {showAiMenu && (
          <div
            style={{ position: 'fixed', inset: 0, zIndex: 49 }}
            onClick={() => setShowAiMenu(false)}
          />
        )}

        {/* Floating sub-menu */}
        {showAiMenu && (
          <div style={{
            position: 'absolute', bottom: 'calc(100% + 10px)', right: 0,
            background: 'var(--surface)', border: '1px solid var(--border)',
            borderRadius: 14, boxShadow: '0 -8px 32px rgba(0,0,0,0.35)',
            zIndex: 50, overflow: 'hidden', minWidth: 168,
          }}>
            <button
              onClick={() => go('/recomendaciones')}
              style={{
                width: '100%', display: 'flex', alignItems: 'center', gap: 10,
                padding: '13px 16px', border: 'none', cursor: 'pointer', fontSize: 14, fontWeight: 500,
                background: isActive('/recomendaciones') ? 'var(--surface-2)' : 'transparent',
                color: isActive('/recomendaciones') ? 'var(--primary)' : 'var(--text)',
              }}
            >
              <Sparkles size={17} strokeWidth={1.8} /> IA Insights
            </button>
            <div style={{ height: 1, background: 'var(--border)' }} />
            <button
              onClick={() => go('/chat')}
              style={{
                width: '100%', display: 'flex', alignItems: 'center', gap: 10,
                padding: '13px 16px', border: 'none', cursor: 'pointer', fontSize: 14, fontWeight: 500,
                background: isActive('/chat') ? 'var(--surface-2)' : 'transparent',
                color: isActive('/chat') ? 'var(--primary)' : 'var(--text)',
              }}
            >
              <BotMessageSquare size={17} strokeWidth={1.8} /> Asesor IA
            </button>
          </div>
        )}

        {/* The actual tab button */}
        <button
          className={isAiRoute ? 'active' : ''}
          onClick={() => setShowAiMenu(o => !o)}
          style={{ flex: 1 }}
        >
          <span className="ico">
            {isActive('/chat')
              ? <BotMessageSquare size={22} strokeWidth={1.8} />
              : <Sparkles size={22} strokeWidth={1.8} />}
          </span>
          IA
        </button>
      </div>
    </nav>
  );
}

// ---------------------------------------------------------------------------
// Inner shell — needs router context, so lives inside BrowserRouter
// ---------------------------------------------------------------------------

function AppShell() {
  const { addTransaction, updateTransaction, deleteTransaction } = useAppContext();
  const [modal, setModal] = useState({ open: false, data: null });
  const [modalError, setModalError] = useState(null);   // shown inside the form when saving fails

  const openModal  = (txn = null) => { setModalError(null); setModal({ open: true, data: txn }); };
  const closeModal = ()           => setModal({ open: false, data: null });

  const saveTxn = async (data) => {
    setModalError(null);
    try {
      if (data.id) await updateTransaction(data.id, data);
      else await addTransaction(data);
      closeModal();
    } catch (err) {
      console.error('Failed to save transaction:', err);
      setModalError(errorMessage(err, 'No pudimos guardar la transacción. Revisa tu conexión e inténtalo de nuevo.'));
    }
  };

  const deleteTxn = async () => {
    setModalError(null);
    try {
      await deleteTransaction(modal.data.id);
      closeModal();
    } catch (err) {
      console.error('Failed to delete transaction:', err);
      setModalError(errorMessage(err, 'No pudimos eliminar la transacción. Inténtalo de nuevo.'));
    }
  };

  return (
    <div className="app">
      <Sidebar />

      <main className="main">
        <div className="mobile-header">
          <div className="brand" style={{ padding: 0 }}>
            <div className="brand-mark" style={{ width: 28, height: 28, fontSize: 14 }}>$</div>
            <div className="brand-name">Finanzas</div>
          </div>
          <AccountMenu variant="compact" />
        </div>

        <PasswordBanner />

        <TutorialHost>
        <Routes>
          <Route path="/"                element={<Dashboard       openTxnForm={openModal} />} />
          <Route path="/transacciones"   element={<Transactions    openTxnForm={openModal} />} />
          <Route path="/presupuesto"     element={<Budget />} />
          <Route path="/recomendaciones" element={<Recommendations />} />
          <Route path="/chat"            element={<Chat />} />
          <Route path="/extractos"       element={<Imports />} />
          <Route path="/extractos/nuevo" element={<ImportWizard />} />
          <Route path="/extractos/:importId" element={<ImportDetail />} />
          <Route path="/grupo"           element={<Group />} />
          <Route path="/cuenta"          element={<Account />} />
        </Routes>
        </TutorialHost>
      </main>

      <BottomNav onNewTxn={() => openModal()} />

      <Modal
        open={modal.open}
        onClose={closeModal}
        title={modal.data?.id ? 'Editar transacción' : 'Nueva transacción'}
      >
        {modalError && <div className="callout error" style={{ marginBottom: 14 }}>{modalError}</div>}
        <TxnForm
          initial={modal.data}
          onSave={saveTxn}
          onCancel={closeModal}
          onDelete={modal.data?.id ? deleteTxn : undefined}
        />
      </Modal>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Root
// ---------------------------------------------------------------------------

// ---------------------------------------------------------------------------
// Reminder for accounts without a password (dismissible for this visit)
// ---------------------------------------------------------------------------

function PasswordBanner() {
  const { me } = useAuth();
  const navigate = useNavigate();
  const [hidden, setHidden] = useState(false);
  if (hidden || me.user.has_password) return null;

  return (
    <div className="top-banner" role="status">
      <KeyRound size={16} style={{ color: 'var(--amber)', flexShrink: 0 }} />
      <span style={{ flex: 1, minWidth: 200 }}>
        Tu cuenta no tiene contraseña: cualquiera que conozca tu usuario puede entrar.
      </span>
      <button className="btn sm primary" onClick={() => navigate('/cuenta')}>Crear contraseña</button>
      <button className="btn icon ghost" onClick={() => setHidden(true)} aria-label="Ocultar aviso" style={{ padding: 4 }}>
        <X size={14} />
      </button>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Session gate: sign-in screen, loading, offline, or the app itself
// ---------------------------------------------------------------------------

function AuthGate() {
  const { status, me, retry } = useAuth();

  // An invite link (?invite=CODE) has done its job once the person is in
  useEffect(() => {
    if (status === 'authenticated' && window.location.search.includes('invite=')) {
      window.history.replaceState(null, '', window.location.pathname);
    }
  }, [status]);

  if (status === 'loading') {
    return (
      <div className="splash">
        <div><LoaderCircle size={28} className="spin" style={{ color: 'var(--primary)' }} /><div style={{ marginTop: 12 }}>Cargando tus finanzas…</div></div>
      </div>
    );
  }
  if (status === 'offline') {
    return (
      <div className="splash">
        <div style={{ maxWidth: 340 }}>
          <div style={{ fontSize: 32, marginBottom: 10 }}>📡</div>
          <div style={{ fontWeight: 600, color: 'var(--text)', marginBottom: 6 }}>No pudimos conectarnos</div>
          <div style={{ fontSize: 14, marginBottom: 18 }}>Revisa tu conexión a internet e inténtalo de nuevo.</div>
          <button className="btn primary" onClick={retry}>Reintentar</button>
        </div>
      </div>
    );
  }
  if (status !== 'authenticated') return <AuthScreen />;

  // key: a different user gets a completely fresh app state
  return (
    <AppProvider key={me.user.id}>
      <BrowserRouter>
        <AppShell />
      </BrowserRouter>
    </AppProvider>
  );
}

// ---------------------------------------------------------------------------
// Root
// ---------------------------------------------------------------------------

export default function App() {
  return (
    <AuthProvider>
      <AuthGate />
    </AuthProvider>
  );
}
