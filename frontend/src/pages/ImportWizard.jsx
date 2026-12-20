/**
 * ImportWizard.jsx — /extractos/nuevo
 *
 *   1. Subir   → UploadStep  (user + PDF → POST /api/imports/parse)
 *   2. Revisar → ReviewStep  (date range, duplicates, subscriptions → POST /api/imports)
 *   3. Listo   → summary + jump straight into categorizing
 */

import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ArrowLeft, ArrowRight, CircleCheck } from 'lucide-react';

import { useAppContext } from '../context/AppContext.jsx';
import UploadStep from '../components/imports/UploadStep.jsx';
import ReviewStep from '../components/imports/ReviewStep.jsx';

const STEPS = [
  { key: 'upload', label: 'Subir' },
  { key: 'review', label: 'Revisar' },
  { key: 'done',   label: 'Listo' },
];

export default function ImportWizard() {
  const navigate = useNavigate();
  const { reloadTransactions } = useAppContext();

  const [step,    setStep]    = useState('upload');
  const [preview, setPreview] = useState(null);
  const [result,  setResult]  = useState(null);

  const handleDone = (imp) => {
    setResult(imp);
    setStep('done');
    // New transactions exist now — refresh the global list (Dashboard, Transacciones)
    reloadTransactions();
  };

  return (
    <div>
      <div className="topbar">
        <div>
          <button className="card-action" onClick={() => navigate('/extractos')}
                  style={{ display: 'inline-flex', alignItems: 'center', gap: 4, marginBottom: 8 }}>
            <ArrowLeft size={13} /> Extractos
          </button>
          <h1 className="page-title">Importar extracto</h1>
        </div>
      </div>

      <Stepper current={step} />

      {step === 'upload' && (
        <UploadStep onParsed={p => { setPreview(p); setStep('review'); }} />
      )}

      {step === 'review' && preview && (
        <ReviewStep preview={preview} onBack={() => setStep('upload')} onDone={handleDone} />
      )}

      {step === 'done' && result && (
        <DoneStep
          result={result}
          onCategorize={() => navigate(`/extractos/${result.id}`)}
          onFinish={() => navigate('/extractos')}
        />
      )}
    </div>
  );
}

function Stepper({ current }) {
  const currentIdx = STEPS.findIndex(s => s.key === current);
  return (
    <div className="stepper">
      {STEPS.map((s, i) => (
        <div key={s.key} style={{ display: 'contents' }}>
          {i > 0 && <span className="sep" />}
          <span className={`step${i === currentIdx ? ' active' : ''}${i < currentIdx ? ' done' : ''}`}>
            <span className="num">{i < currentIdx ? '✓' : i + 1}</span>
            {s.label}
          </span>
        </div>
      ))}
    </div>
  );
}

function DoneStep({ result, onCategorize, onFinish }) {
  const imported = result.rows_imported ?? 0;
  return (
    <div className="card" style={{ maxWidth: 560, textAlign: 'center', padding: '40px 28px' }}>
      <CircleCheck size={44} style={{ color: 'var(--green)', marginBottom: 12 }} />
      <div style={{ fontSize: 20, fontWeight: 600 }}>
        {imported > 0
          ? `¡Listo! Importamos ${imported} transacci${imported === 1 ? 'ón' : 'ones'}`
          : '¡Listo!'}
      </div>
      <div style={{ color: 'var(--text-dim)', fontSize: 14, margin: '10px 0 24px', lineHeight: 1.6 }}>
        {result.rows_merged > 0 && <>{result.rows_merged} suscripci{result.rows_merged === 1 ? 'ón quedó' : 'ones quedaron'} con el monto real. </>}
        {result.rows_skipped > 0 && <>{result.rows_skipped} movimientos no se importaron (duplicados, fuera de rango o ya importados). </>}
        {imported > 0 && <>Ahora solo falta confirmar el nombre y la categoría de cada una.</>}
      </div>
      <div style={{ display: 'flex', gap: 10, justifyContent: 'center', flexWrap: 'wrap' }}>
        <button className="btn" onClick={onFinish}>Ver extractos</button>
        {imported > 0 && (
          <button className="btn primary" onClick={onCategorize}>
            Categorizar ahora <ArrowRight size={15} />
          </button>
        )}
      </div>
    </div>
  );
}
