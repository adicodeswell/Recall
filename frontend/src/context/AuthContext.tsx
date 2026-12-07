import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";
import { apiClient } from "../services/apiClient";
import type { ByokConfig, UserProfile } from "../types/api";

const TOKEN_STORAGE_KEY = "recall_auth_token";

interface AuthContextValue {
  token: string | null;
  user: UserProfile | null;
  loadingUser: boolean;
  byok: ByokConfig | null;
  setToken: (token: string | null) => void;
  setByok: (config: ByokConfig | null) => void;
  refreshUser: () => Promise<void>;
  logout: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [token, setTokenState] = useState<string | null>(() =>
    sessionStorage.getItem(TOKEN_STORAGE_KEY)
  );
  const [user, setUser] = useState<UserProfile | null>(null);
  const [loadingUser, setLoadingUser] = useState<boolean>(Boolean(token));
  // BYOK credentials stay strictly in memory and are cleared on logout.
  const [byok, setByok] = useState<ByokConfig | null>(null);

  const setToken = useCallback((nextToken: string | null) => {
    if (nextToken) {
      sessionStorage.setItem(TOKEN_STORAGE_KEY, nextToken);
    } else {
      sessionStorage.removeItem(TOKEN_STORAGE_KEY);
    }
    setTokenState(nextToken);
  }, []);

  const logout = useCallback(() => {
    sessionStorage.removeItem(TOKEN_STORAGE_KEY);
    setTokenState(null);
    setUser(null);
    setByok(null);
  }, []);

  const refreshUser = useCallback(async () => {
    if (!token) {
      setUser(null);
      setLoadingUser(false);
      return;
    }
    // Only block rendering on initial load when no user profile is loaded yet.
    setLoadingUser((prev) => (user === null ? true : prev));
    try {
      const profile = await apiClient.getMe(token);
      setUser(profile);
    } catch {
      logout();
    } finally {
      setLoadingUser(false);
    }
  }, [token, user, logout]);

  useEffect(() => {
    void refreshUser();
    // Only re-fetch automatically when the auth token changes.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token]);

  return (
    <AuthContext.Provider
      value={{
        token,
        user,
        loadingUser,
        byok,
        setToken,
        setByok,
        refreshUser,
        logout,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider");
  }
  return ctx;
}
