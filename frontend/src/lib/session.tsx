import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { api, applyToken, getSession, serverLogout, setSession, type Role, type Session, type TokenOut } from "./api";
import type { PublicConfig } from "./types";
import { isLang, useI18n } from "../i18n";
import { load, save } from "./storage";

const NOTICE = "maganty_notice";
/** The one-time notice for the sign-in page (e.g. "your account was deleted"). */
export function takeNotice(): string | null {
  const n = load(NOTICE);
  if (n) save(NOTICE, null);
  return n;
}

export type RegisterBody = {
  role: Role; name: string; email: string; phone: string; password: string; language: string; accept_terms: boolean;
  invite_code?: string;
};

type Ctx = {
  session: Session | null;
  config: PublicConfig | null;
  login: (email: string, password: string) => Promise<Session>;
  demoLogin: (email: string) => Promise<Session>;
  register: (body: RegisterBody) => Promise<Session>;
  /** Apply new tokens (after a password change) or updated profile fields. */
  update: (patch: Partial<Session> | TokenOut) => void;
  /** Sign out; an optional notice (a string key) is shown once on the sign-in page. */
  logout: (notice?: string) => Promise<void>;
};
const SessionCtx = createContext<Ctx | null>(null);

export function SessionProvider({ children }: { children: ReactNode }) {
  const { setLang } = useI18n();
  const [session, setS] = useState<Session | null>(() => getSession());
  const [config, setConfig] = useState<PublicConfig | null>(null);

  useEffect(() => {
    api<PublicConfig>("/config", { auth: false }).then(setConfig).catch(() => setConfig(null));
    const onLogout = () => setS(null);
    // another tab signed in or out: follow it
    const onStorage = (e: StorageEvent) => { if (e.key === "maganty_session") setS(getSession()); };
    window.addEventListener("maganty:logout", onLogout);
    window.addEventListener("storage", onStorage);
    return () => { window.removeEventListener("maganty:logout", onLogout); window.removeEventListener("storage", onStorage); };
  }, []);

  const signedIn = useCallback((r: TokenOut) => {
    const s = applyToken(r);
    if (isLang(r.language)) setLang(r.language);  // the account's language wins after sign-in
    setS(s);
    return s;
  }, [setLang]);

  const login = useCallback(async (email: string, password: string) =>
    signedIn(await api<TokenOut>("/auth/login", { method: "POST", body: { email, password }, auth: false })), [signedIn]);
  const demoLogin = useCallback(async (email: string) =>
    signedIn(await api<TokenOut>("/auth/demo-login", { method: "POST", body: { email }, auth: false })), [signedIn]);
  const register = useCallback(async (body: RegisterBody) =>
    signedIn(await api<TokenOut>("/auth/register", { method: "POST", body, auth: false })), [signedIn]);

  const update = useCallback((patch: Partial<Session> | TokenOut) => {
    if ("access_token" in patch) { setS(applyToken(patch)); return; }
    setS((cur) => {
      if (!cur) return cur;
      const next = { ...cur, ...patch };
      setSession(next);
      return next;
    });
  }, []);

  const logout = useCallback(async (notice?: string) => {
    await serverLogout();
    if (typeof notice === "string") save(NOTICE, notice);
    setS(null);
  }, []);

  return <SessionCtx.Provider value={{ session, config, login, demoLogin, register, update, logout }}>{children}</SessionCtx.Provider>;
}

export function useSession(): Ctx {
  const v = useContext(SessionCtx);
  if (!v) throw new Error("useSession outside SessionProvider");
  return v;
}
