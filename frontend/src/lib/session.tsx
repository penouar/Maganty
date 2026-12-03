import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { api, getSession, setSession, type Role, type Session } from "./api";
import type { PublicConfig } from "./types";

type Ctx = {
  session: Session | null;
  config: PublicConfig | null;
  login: (email: string, password: string) => Promise<Session>;
  logout: () => void;
};
const SessionCtx = createContext<Ctx | null>(null);

export function SessionProvider({ children }: { children: ReactNode }) {
  const [session, setS] = useState<Session | null>(() => getSession());
  const [config, setConfig] = useState<PublicConfig | null>(null);

  useEffect(() => {
    api<PublicConfig>("/config", { auth: false }).then(setConfig).catch(() => setConfig(null));
    const onLogout = () => setS(null);
    window.addEventListener("maganty:logout", onLogout);
    return () => window.removeEventListener("maganty:logout", onLogout);
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    const r = await api<{ access_token: string; role: Role; user_id: number; name: string }>("/auth/login", {
      method: "POST", body: { email, password }, auth: false,
    });
    const s: Session = { token: r.access_token, role: r.role, userId: r.user_id, name: r.name };
    setSession(s);
    setS(s);
    return s;
  }, []);

  const logout = useCallback(() => {
    setSession(null);
    setS(null);
  }, []);

  return <SessionCtx.Provider value={{ session, config, login, logout }}>{children}</SessionCtx.Provider>;
}

export function useSession(): Ctx {
  const v = useContext(SessionCtx);
  if (!v) throw new Error("useSession outside SessionProvider");
  return v;
}
