import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { STRINGS as BASE } from "./strings";
import { ACCOUNT_STRINGS as ACC } from "./accounts";
import { LINK_STRINGS as LNK } from "./links";
import { NAV_STRINGS as NAV } from "./nav";
import { HEALTH_STRINGS as HEA } from "./health";
import { load, save } from "../lib/storage";

export type Lang = "darija" | "ar" | "fr" | "en";
const STRINGS = {
  en: { ...BASE.en, ...ACC.en, ...LNK.en, ...NAV.en, ...HEA.en }, fr: { ...BASE.fr, ...ACC.fr, ...LNK.fr, ...NAV.fr, ...HEA.fr },
  darija: { ...BASE.darija, ...ACC.darija, ...LNK.darija, ...NAV.darija, ...HEA.darija },
  ar: { ...BASE.ar, ...ACC.ar, ...LNK.ar, ...NAV.ar, ...HEA.ar },
};
export type Key = keyof typeof STRINGS.en;
export type Vars = Record<string, string | number>;

export const LANGS: { code: Lang; label: string }[] = [
  { code: "darija", label: "الدارجة" },
  { code: "ar", label: "العربية" },
  { code: "fr", label: "Français" },
  { code: "en", label: "English" },
];
const RTL = new Set<Lang>(["darija", "ar"]);
export const isLang = (x: unknown): x is Lang => typeof x === "string" && LANGS.some((l) => l.code === x);

export function translate(lang: Lang, key: Key, vars?: Vars): string {
  const table = STRINGS[lang] as Record<string, string>;
  const s = table[key] ?? (STRINGS.en as Record<string, string>)[key] ?? key;
  return vars ? s.replace(/\{(\w+)\}/g, (_, k: string) => String(vars[k] ?? "")) : s;
}

/** Speech locales: Darija tries ar-MA first, then Modern Standard Arabic. */
export const LOCALES: Record<Lang, string[]> = { darija: ["ar-MA", "ar"], ar: ["ar-SA", "ar"], fr: ["fr-FR"], en: ["en-US"] };

type I18n = {
  lang: Lang;
  dir: "rtl" | "ltr";
  setLang: (l: Lang) => void;
  t: (key: Key, vars?: Vars) => string;
  names: (list: string[] | undefined) => string;
};
const Ctx = createContext<I18n | null>(null);

export function I18nProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<Lang>(() => {
    const saved = load("maganty_lang");
    return isLang(saved) ? saved : "darija";
  });
  const dir = RTL.has(lang) ? "rtl" : "ltr";
  useEffect(() => {
    document.documentElement.lang = lang === "darija" ? "ar-MA" : lang;
    document.documentElement.dir = dir;
    save("maganty_lang", lang);
  }, [lang, dir]);
  const value = useMemo<I18n>(() => {
    const t = (key: Key, vars?: Vars) => translate(lang, key, vars);
    return {
      lang, dir, setLang: setLangState, t,
      names: (list) => {
        if (!list || !list.length) return t("yourCg");
        return list.length === 1 ? list[0] : list.slice(0, -1).join(", ") + t("and") + list[list.length - 1];
      },
    };
  }, [lang, dir]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useI18n(): I18n {
  const v = useContext(Ctx);
  if (!v) throw new Error("useI18n outside I18nProvider");
  return v;
}
