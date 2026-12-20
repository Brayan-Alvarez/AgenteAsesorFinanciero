/**
 * TutorialDialog.jsx — A short step-by-step card (3–5 steps) for one section.
 * Keyboard: ← → to move, Esc to close.
 */

import { useEffect, useState } from 'react';
import { ArrowLeft, ArrowRight, X } from 'lucide-react';

export default function TutorialDialog({ tutorial, onClose }) {
  const [index, setIndex] = useState(0);
  const steps = tutorial.steps;
  const step = steps[index];
  const isLast = index === steps.length - 1;

  useEffect(() => {
    const onKey = (e) => {
      if (e.key === 'Escape') onClose();
      if (e.key === 'ArrowRight') setIndex(i => Math.min(i + 1, steps.length - 1));
      if (e.key === 'ArrowLeft') setIndex(i => Math.max(i - 1, 0));
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose, steps.length]);

  return (
    <div className="modal-overlay" onClick={onClose}>
      <div className="tutorial" role="dialog" aria-modal="true" aria-labelledby="tutorial-step-title"
           onClick={e => e.stopPropagation()}>
        <div className="tutorial-top">
          <span className="tutorial-eyebrow">{tutorial.title}</span>
          <button className="btn icon ghost" onClick={onClose} aria-label="Cerrar guía" style={{ padding: 6 }}>
            <X size={15} />
          </button>
        </div>

        <div className="tutorial-icon" aria-hidden="true">{step.icon}</div>
        <h3 id="tutorial-step-title" className="tutorial-title">{step.title}</h3>
        <p className="tutorial-body">{step.body}</p>

        <div className="tutorial-dots" aria-label={`Paso ${index + 1} de ${steps.length}`}>
          {steps.map((s, i) => (
            <button key={s.title} className={i === index ? 'on' : ''} onClick={() => setIndex(i)}
                    aria-label={`Ir al paso ${i + 1}`} />
          ))}
        </div>

        <div className="tutorial-actions">
          {index > 0 ? (
            <button className="btn ghost" onClick={() => setIndex(i => i - 1)}><ArrowLeft size={15} /> Anterior</button>
          ) : (
            <button className="btn ghost" onClick={onClose}>Saltar</button>
          )}
          {isLast ? (
            <button className="btn primary" onClick={onClose} autoFocus>¡Entendido!</button>
          ) : (
            <button className="btn primary" onClick={() => setIndex(i => i + 1)} autoFocus>Siguiente <ArrowRight size={15} /></button>
          )}
        </div>
      </div>
    </div>
  );
}
