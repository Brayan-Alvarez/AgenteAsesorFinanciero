/**
 * TutorialHost.jsx — First-visit tutorials + the always-available help button.
 *
 *   - Resolves the current "topic" from the URL (or from a page's
 *     useTutorialTopic override, e.g. the active Presupuesto tab).
 *   - The first time a person reaches a topic, its tutorial opens by itself.
 *     Closing it marks it as seen ON THE ACCOUNT, so it doesn't reappear on
 *     another device.
 *   - The subtle "?" button in the corner reopens it whenever they need a reminder.
 */

import { useCallback, useEffect, useMemo, useState } from 'react';
import { useLocation } from 'react-router-dom';
import { CircleHelp } from 'lucide-react';

import { TUTORIALS } from '../../data/tutorials.js';
import { markTutorialSeen } from '../../api/client.js';
import { useAuth } from '../../context/authContext.js';
import { TutorialContext } from './tutorialContext.js';
import TutorialDialog from './TutorialDialog.jsx';

function topicForPath(path) {
  if (path === '/') return 'inicio';
  if (path === '/extractos/nuevo') return 'extractos-importar';
  if (/^\/extractos\/.+/.test(path)) return 'extractos-detalle';
  const first = path.split('/')[1];
  return TUTORIALS[first] ? first : null;
}

export default function TutorialHost({ children }) {
  const location = useLocation();
  const { me, setMe } = useAuth();
  const [override, setOverride] = useState(null);
  const [openTopic, setOpenTopic] = useState(null);

  const topic = override ?? topicForPath(location.pathname);
  const seen = useMemo(() => me.tutorials_seen ?? [], [me.tutorials_seen]);

  // First visit to this topic → open its tutorial after the page has rendered
  useEffect(() => {
    if (!topic || !TUTORIALS[topic] || seen.includes(topic)) return undefined;
    const timer = setTimeout(() => setOpenTopic(topic), 450);
    return () => clearTimeout(timer);
  }, [topic, seen]);

  const close = useCallback(() => {
    const finished = openTopic;
    setOpenTopic(null);
    if (finished && !seen.includes(finished)) {
      setMe(prev => ({ ...prev, tutorials_seen: [...(prev.tutorials_seen ?? []), finished] }));
      markTutorialSeen(finished).catch(() => { /* still hidden for this visit */ });
    }
  }, [openTopic, seen, setMe]);

  const contextValue = useMemo(() => ({ setOverride }), []);

  return (
    <TutorialContext.Provider value={contextValue}>
      {children}

      {topic && TUTORIALS[topic] && (
        <button className="help-fab" onClick={() => setOpenTopic(topic)}
                aria-label="¿Cómo funciona esta sección?" title="¿Cómo funciona esta sección?">
          <CircleHelp size={18} />
        </button>
      )}

      {openTopic && TUTORIALS[openTopic] && (
        <TutorialDialog key={openTopic} tutorial={TUTORIALS[openTopic]} onClose={close} />
      )}
    </TutorialContext.Provider>
  );
}
