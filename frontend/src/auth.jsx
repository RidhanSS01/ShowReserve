import { createContext, useCallback, useContext, useEffect, useState } from "react";

import { api } from "./api.js";

const AuthContext = createContext(null);
export const useAuth = () => useContext(AuthContext);

// The session cookie is the source of truth; nothing about the user is kept in localStorage.
export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [ready, setReady] = useState(false);

  const refresh = useCallback(async () => {
    try {
      setUser(await api.get("/auth/me"));
    } catch {
      setUser(null);
    } finally {
      setReady(true);
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const signIn = async (identifier, password) =>
    setUser(await api.post("/auth/session", { identifier, password }));

  const signOut = async () => {
    await api.del("/auth/session");
    setUser(null);
  };

  return (
    <AuthContext.Provider value={{ user, ready, signIn, signOut, refresh }}>{children}</AuthContext.Provider>
  );
}
