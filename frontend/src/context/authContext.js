/**
 * authContext.js — The signed-in session, available anywhere via useAuth().
 *
 *   status    'loading' | 'anonymous' | 'authenticated' | 'offline' (couldn't reach the server)
 *   me        { user, household, members, shares, tutorials_seen } from GET /api/auth/me
 *   signIn / signUp / signOut, setMe (after account/group changes), retry (when offline)
 *
 * The provider component lives in AuthProvider.jsx (React Fast Refresh needs
 * component files to export only components).
 */

import { createContext, useContext } from 'react';

export const AuthContext = createContext(null);

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside <AuthProvider>.');
  return ctx;
}
