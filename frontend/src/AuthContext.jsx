/**
 * AuthContext.jsx — État auth global (token JWT + user)
 *
 * Usage :
 *   const { user, login, logout, loading } = useAuth();
 */

import { createContext, useContext, useState, useEffect } from 'react';
import { auth as authApi, getToken, setToken } from './api';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user,    setUser]    = useState(null);
  // vrai tant que le token n'est pas vérifié (faux d'emblée sans token)
  const [loading, setLoading] = useState(() => !!getToken());

  // Au montage : si un token existe, récupérer le profil utilisateur
  useEffect(() => {
    if (!getToken()) return;

    authApi.me()
      .then(setUser)
      .catch(() => setToken(null)) // token expiré ou invalide
      .finally(() => setLoading(false));
  }, []);

  const login = async (email, password) => {
    const data = await authApi.login(email, password);
    setToken(data.access_token);
    const me = await authApi.me();
    setUser(me);
    return me;
  };

  // Jeton de confirmation renvoyé par l'API en développement seulement (pas de SMTP)
  const [devVerificationToken, setDevVerificationToken] = useState('');

  const register = async (email, password, name, turnstileToken = '', age15 = false) => {
    const data = await authApi.register(email, password, name, turnstileToken, age15);
    setToken(data.access_token);
    setDevVerificationToken(data._dev_verification_token || '');
    const me = await authApi.me();
    setUser(me);
    return me;
  };

  // Relit le profil (après la confirmation de l'adresse, par exemple)
  const refreshUser = async () => {
    if (!getToken()) return null;
    const me = await authApi.me();
    setUser(me);
    return me;
  };

  const logout = () => {
    setToken(null);
    setUser(null);
    setDevVerificationToken('');
  };

  return (
    <AuthContext.Provider value={{ user, loading, login, register, logout, refreshUser, devVerificationToken }}>
      {children}
    </AuthContext.Provider>
  );
}

export const useAuth = () => useContext(AuthContext);
