import { Brain, Sparkles } from 'lucide-react';
import { SUGGESTION_SOURCES } from '../../utils/importFormat.js';

/** Small pill telling where a suggested category came from (tu regla / IA / similar...). */
export default function SourceBadge({ source }) {
  const info = SUGGESTION_SOURCES[source];
  if (!info) return null;
  const Icon = info.tone === 'ai' ? Sparkles : info.tone === 'rule' ? Brain : null;
  return (
    <span className={`badge ${info.tone}`} title={info.hint}>
      {Icon && <Icon size={10} />}
      {info.label}
    </span>
  );
}
