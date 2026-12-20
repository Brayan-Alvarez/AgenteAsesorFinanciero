/**
 * Chat.jsx — Interfaz conversacional con el agente LangGraph.
 *
 * The agent answers about the view chosen with the selector (Grupo or one
 * person). The backend enforces it: the agent can't read anyone else's data.
 */

import { useEffect, useRef, useState } from 'react';
import { BotMessageSquare, Send } from 'lucide-react';

import { errorMessage, sendMessage } from '../api/client.js';
import { useAppContext } from '../context/AppContext.jsx';
import { useAuth } from '../context/authContext.js';
import UserToggle from '../components/UserToggle.jsx';

// ---------------------------------------------------------------------------
// Message bubble
// ---------------------------------------------------------------------------

function MessageBubble({ role, text }) {
  const isUser = role === 'user';
  return (
    <div style={{ display: 'flex', justifyContent: isUser ? 'flex-end' : 'flex-start', gap: 10, alignItems: 'flex-end' }}>
      {!isUser && (
        <div style={{
          width: 28, height: 28, borderRadius: '50%', flexShrink: 0,
          background: 'var(--primary-soft)', border: '1px solid var(--border)',
          display: 'grid', placeItems: 'center', color: 'var(--primary)',
        }}>
          <BotMessageSquare size={14} />
        </div>
      )}
      <div style={{
        maxWidth: '70%',
        padding: '10px 14px',
        borderRadius: isUser ? '16px 16px 4px 16px' : '16px 16px 16px 4px',
        fontSize: 14,
        lineHeight: 1.55,
        wordBreak: 'break-word',
        ...(isUser
          ? { background: 'var(--primary-2)', color: '#fff' }
          : { background: 'var(--surface)', border: '1px solid var(--border)', color: 'var(--text)' }),
      }}>
        {text.split('\n').map((line, i, arr) => (
          <span key={i}>{line}{i < arr.length - 1 && <br />}</span>
        ))}
      </div>
    </div>
  );
}

function TypingIndicator() {
  return (
    <div style={{ display: 'flex', alignItems: 'flex-end', gap: 10 }}>
      <div style={{
        width: 28, height: 28, borderRadius: '50%', flexShrink: 0,
        background: 'var(--primary-soft)', border: '1px solid var(--border)',
        display: 'grid', placeItems: 'center', color: 'var(--primary)',
      }}>
        <BotMessageSquare size={14} />
      </div>
      <div style={{
        padding: '10px 14px',
        borderRadius: '16px 16px 16px 4px',
        background: 'var(--surface)',
        border: '1px solid var(--border)',
        color: 'var(--text-dim)',
        fontSize: 14,
        display: 'flex', alignItems: 'center', gap: 8,
      }}>
        <span>El asesor está pensando</span>
        <span style={{ display: 'inline-flex', gap: 3, fontSize: '1.1rem', color: 'var(--text-mute)' }}>
          <span>.</span><span>.</span><span>.</span>
        </span>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Chat page
// ---------------------------------------------------------------------------

const SUGGESTIONS = [
  '¿Cómo voy este mes?',
  '¿En qué estoy gastando más?',
  '¿Puedo comprar algo de $500.000?',
  '¿Cuándo termino de pagar mis deudas?',
];

export default function Chat() {
  const { chatHistory, setChatHistory, users, userFilter, setUserFilter } = useAppContext();
  const { me } = useAuth();
  const [input,   setInput]   = useState('');
  const [loading, setLoading] = useState(false);
  const bottomRef = useRef(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [chatHistory, loading]);

  const addMsg = (role, text) => setChatHistory(prev => [...prev, { role, text }]);

  const handleSend = async (preset) => {
    const text = (typeof preset === 'string' ? preset : input).trim();
    if (!text || loading) return;
    setInput('');
    addMsg('user', text);
    setLoading(true);
    // Snapshot history BEFORE the new user message is added (React batches the
    // state update from addMsg, so chatHistory here still has the old value).
    // The backend receives history = previous turns + message = current turn.
    const historyForApi = chatHistory.map(m => ({ role: m.role, content: m.text }));
    try {
      const data = await sendMessage(text, historyForApi, userFilter === 'all' ? null : userFilter);
      addMsg('agent', data.reply);
    } catch (err) {
      addMsg('agent', `⚠ ${errorMessage(err, 'No pude responder en este momento. Inténtalo de nuevo en unos minutos.')}`);
    } finally {
      setLoading(false);
    }
  };

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); handleSend(); }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: 'calc(100vh - 56px)' }}>
      {/* Page header */}
      <div className="topbar" style={{ marginBottom: 0, paddingBottom: 20, borderBottom: '1px solid var(--border)', flexShrink: 0 }}>
        <div>
          <h1 className="page-title" style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <BotMessageSquare size={26} /> Asesor IA
          </h1>
          <div className="page-sub">
            {users.length > 1
              ? `Respondo sobre los datos de ${userFilter === 'all' ? 'todo el grupo' : (userFilter === me.user.id ? 'ti' : users.find(u => u.id === userFilter)?.name)}`
              : 'Pregúntame sobre tu presupuesto, tus gastos o tus deudas'}
          </div>
        </div>
        <UserToggle value={userFilter} onChange={setUserFilter} />
      </div>

      {/* Message list */}
      <div style={{
        flex: 1, overflowY: 'auto',
        padding: '20px 0',
        display: 'flex', flexDirection: 'column', gap: 12,
      }}>
        {chatHistory.map((msg, i) => (
          <MessageBubble key={i} role={msg.role} text={msg.text} />
        ))}
        {/* First visit: example questions, one tap to ask */}
        {chatHistory.length === 1 && !loading && (
          <div className="chat-suggestions">
            {SUGGESTIONS.map(q => (
              <button key={q} className="chat-chip" onClick={() => handleSend(q)}>{q}</button>
            ))}
          </div>
        )}
        {loading && <TypingIndicator />}
        <div ref={bottomRef} />
      </div>

      {/* Input area */}
      <div style={{
        display: 'flex', alignItems: 'flex-end', gap: 10,
        paddingTop: 16,
        borderTop: '1px solid var(--border)',
        flexShrink: 0,
      }}>
        <textarea
          value={input}
          onChange={e => setInput(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="Escribe tu pregunta… (Enter para enviar)"
          disabled={loading}
          rows={2}
          className="input"
          style={{
            flex: 1, resize: 'none',
            ...(loading ? { opacity: 0.6, cursor: 'not-allowed' } : {}),
          }}
        />
        <button
          onClick={handleSend}
          disabled={loading || !input.trim()}
          className="btn primary"
          style={{
            padding: '11px 16px', flexShrink: 0,
            ...(loading || !input.trim() ? { opacity: 0.5, cursor: 'not-allowed' } : {}),
          }}
          aria-label="Enviar"
        >
          <Send size={16} />
        </button>
      </div>
    </div>
  );
}
