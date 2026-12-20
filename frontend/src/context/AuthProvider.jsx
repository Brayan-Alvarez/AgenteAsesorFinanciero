/**
 * AuthProvider.jsx — Keeps the session: restores it on load, signs in/up/out,
 * and returns to the sign-in screen when the backend says the session ended.
 */

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';

import { getMe, login, register, session } from '../api/client.js';
import { AuthContext } from './authContext.js';

export default function AuthProvider({ children }) {
  const [status, setStatus] = useState(() => (session.get() ? 'loading' : 'anonymous'));
  const [me,     setMe]     = useState(null);
  // Shown on the sign-in screen after an automatic sign-out
  const [notice, setNotice] = useState(null);
  // Read inside the 'auth:expired' listener without re-subscribing on every change
  const statusRef = useRef(status);
  useEffect(() => { statusRef.current = status; }, [status]);

  // Restore a saved session. A 401 means it expired (the client interceptor
  // already cleared it); any other failure is connectivity → 'offline' + retry,
  // instead of signing the person out because their Wi-Fi blinked.
  const loadMe = useCallback(() => {
    getMe()
      .then(data => { setMe(data); setStatus('authenticated'); })
      .catch(err => setStatus(err.response?.status === 401 ? 'anonymous' : 'offline'));
  }, []);

  // status already starts as 'loading' when a token exists (see useState above)
  useEffect(() => { if (session.get()) loadMe(); }, [loadMe]);

  const restore = useCallback(() => { setStatus('loading'); loadMe(); }, [loadMe]);

  // Any request answering 401 (expired / revoked session) lands here
  useEffect(() => {
    const onExpired = () => {
      if (statusRef.current === 'authenticated') {
        setNotice('Tu sesión terminó. Vuelve a iniciar sesión para continuar.');
      }
      setMe(null);
      setStatus('anonymous');
    };
    window.addEventListener('auth:expired', onExpired);
    return () => window.removeEventListener('auth:expired', onExpired);
  }, []);

  const startSession = useCallback(({ token, me: data }) => {
    session.set(token);
    setMe(data);
    setNotice(null);
    setStatus('authenticated');
  }, []);

  const signIn = useCallback(async (username, password) => {
    startSession(await login(username, password));
  }, [startSession]);

  const signUp = useCallback(async (data) => {
    startSession(await register(data));
  }, [startSession]);

  const signOut = useCallback(() => {
    session.clear();
    setMe(null);
    setNotice(null);
    setStatus('anonymous');
  }, []);

  const value = useMemo(() => ({
    status, me, setMe, notice, signIn, signUp, signOut, retry: restore,
  }), [status, me, notice, signIn, signUp, signOut, restore]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
