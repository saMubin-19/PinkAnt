import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { ApiError, SESSION_EXPIRED_EVENT } from "../../lib/api/client";
import { getCurrentUser, loginRequest, type LoginCredentials, type UserProfile } from "./authApi";

const SESSION_TOKEN_KEY = "pinkant.accessToken";

export type AuthStatus = "loading" | "anonymous" | "authenticated" | "error";

export type AuthContextValue = {
  accessToken: string | null;
  user: UserProfile | null;
  status: AuthStatus;
  error: string | null;
  login: (credentials: LoginCredentials) => Promise<void>;
  logout: () => void;
  retrySession: () => void;
};

export const AuthContext = createContext<AuthContextValue | null>(null);

function readSessionToken(): string | null {
  try {
    return window.sessionStorage.getItem(SESSION_TOKEN_KEY);
  } catch {
    return null;
  }
}

function saveSessionToken(token: string | null): void {
  try {
    if (token) window.sessionStorage.setItem(SESSION_TOKEN_KEY, token);
    else window.sessionStorage.removeItem(SESSION_TOKEN_KEY);
  } catch {
    // Authentication can continue in memory if browser storage is unavailable.
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [accessToken, setAccessToken] = useState<string | null>(null);
  const [user, setUser] = useState<UserProfile | null>(null);
  const [status, setStatus] = useState<AuthStatus>("loading");
  const [error, setError] = useState<string | null>(null);
  const [restoreAttempt, setRestoreAttempt] = useState(0);

  useEffect(() => {
    const token = readSessionToken();
    if (!token) {
      setAccessToken(null);
      setUser(null);
      setStatus("anonymous");
      setError(null);
      return;
    }

    const controller = new AbortController();
    setAccessToken(token);
    setStatus("loading");
    setError(null);
    void getCurrentUser(token, controller.signal)
      .then((profile) => {
        setUser(profile);
        setStatus("authenticated");
      })
      .catch((reason: unknown) => {
        if (controller.signal.aborted) return;
        if (reason instanceof ApiError && reason.status === 401) {
          saveSessionToken(null);
          setAccessToken(null);
          setUser(null);
          setStatus("anonymous");
          return;
        }
        setStatus("error");
        setError(reason instanceof Error ? reason.message : "Your session could not be checked.");
      });

    return () => controller.abort();
  }, [restoreAttempt]);

  const login = useCallback(async (credentials: LoginCredentials) => {
    setStatus("loading");
    setError(null);
    try {
      const result = await loginRequest(credentials);
      saveSessionToken(result.access_token);
      setAccessToken(result.access_token);
      setUser(result.user);
      setStatus("authenticated");
    } catch (reason) {
      setUser(null);
      setAccessToken(null);
      setStatus("anonymous");
      throw reason;
    }
  }, []);

  const logout = useCallback(() => {
    saveSessionToken(null);
    setAccessToken(null);
    setUser(null);
    setError(null);
    setStatus("anonymous");
  }, []);

  useEffect(() => {
    window.addEventListener(SESSION_EXPIRED_EVENT, logout);
    return () => window.removeEventListener(SESSION_EXPIRED_EVENT, logout);
  }, [logout]);

  const retrySession = useCallback(() => setRestoreAttempt((attempt) => attempt + 1), []);
  const value = useMemo(
    () => ({ accessToken, user, status, error, login, logout, retrySession }),
    [accessToken, user, status, error, login, logout, retrySession],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used inside AuthProvider.");
  return context;
}
