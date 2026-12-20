import { useEffect, useState } from 'react';
import { X } from 'lucide-react';

/**
 * Toast — temporary notification in the top-right corner.
 *
 * Disappears by itself after `duration` ms (or when closed). Hovering pauses the
 * timer so a long message can be read calmly.
 *
 * Props:
 *   tone     — 'warn' | 'error' | 'info'
 *   title    — bold first line
 *   children — body
 *   duration — ms before auto-dismiss (default 12s)
 *   onClose  — called once when it disappears
 */
export default function Toast({ tone = 'info', title, children, duration = 12000, onClose }) {
  const [hovered, setHovered] = useState(false);

  useEffect(() => {
    if (hovered) return undefined;
    const timer = setTimeout(onClose, duration);
    return () => clearTimeout(timer);
  }, [hovered, duration, onClose]);

  return (
    <div
      className={`toast ${tone}`}
      role="status"
      aria-live="polite"
      onMouseEnter={() => setHovered(true)}
      onMouseLeave={() => setHovered(false)}
    >
      <div style={{ flex: 1, minWidth: 0 }}>
        {title && <div className="toast-title">{title}</div>}
        <div className="toast-body">{children}</div>
      </div>
      <button className="btn icon ghost" onClick={onClose} aria-label="Cerrar aviso" style={{ padding: 4 }}>
        <X size={14} />
      </button>
      {/* Shrinking bar = time left before it hides (pauses on hover) */}
      <div className="toast-timer" style={{ animationDuration: `${duration}ms`, animationPlayState: hovered ? 'paused' : 'running' }} />
    </div>
  );
}
