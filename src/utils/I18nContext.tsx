import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react';
import { LANG_STORAGE_KEY, getInitialLang, pickText, t as translate, type Lang } from './i18n';
import type { BilingualFields } from '../types/pyxray';

interface I18nContextValue {
  lang: Lang;
  setLang: (next: Lang) => void;
  toggleLang: () => void;
  t: (key: string, vars?: Record<string, string | number>) => string;
  pick: <T extends { i18n?: BilingualFields }>(
    obj: T | null | undefined,
    field: string,
    fallback?: string,
  ) => string;
}

const I18nContext = createContext<I18nContextValue | null>(null);

export function I18nProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<Lang>(() => getInitialLang());

  useEffect(() => {
    document.documentElement.lang = lang === 'zh' ? 'zh-CN' : 'en';
    document.title = translate(lang, 'appTitle');
  }, [lang]);

  const setLang = useCallback((next: Lang) => {
    setLangState(next);
    try {
      window.localStorage.setItem(LANG_STORAGE_KEY, next);
    } catch {
      // ignore storage failure in restricted frames
    }
  }, []);
  const toggleLang = useCallback(() => setLang(lang === 'en' ? 'zh' : 'en'), [lang, setLang]);

  const t = useCallback(
    (key: string, vars?: Record<string, string | number>) => translate(lang, key, vars),
    [lang],
  );

  const pick = useCallback(
    <T extends { i18n?: BilingualFields }>(obj: T | null | undefined, field: string, fallback = '') =>
      pickText(lang, obj, field, fallback),
    [lang],
  );

  return (
    <I18nContext.Provider value={{ lang, setLang, toggleLang, t, pick }}>{children}</I18nContext.Provider>
  );
}

export function useI18n(): I18nContextValue {
  const ctx = useContext(I18nContext);
  if (!ctx) {
    throw new Error('useI18n must be used within I18nProvider');
  }
  return ctx;
}
