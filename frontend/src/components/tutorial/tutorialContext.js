/**
 * tutorialContext.js — Lets a page say which tutorial applies right now.
 *
 * Most pages don't need it (the topic comes from the URL). Pages with tabs call
 * useTutorialTopic('presupuesto-debts') so the help button and the first-visit
 * tutorial follow the tab the person is looking at.
 */

import { createContext, useContext, useEffect } from 'react';

export const TutorialContext = createContext({ setOverride: () => {} });

export function useTutorialTopic(topic) {
  const { setOverride } = useContext(TutorialContext);
  useEffect(() => {
    setOverride(topic);
    return () => setOverride(null);
  }, [topic, setOverride]);
}
