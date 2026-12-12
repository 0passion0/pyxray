import catalog from '../../pyxray/i18n/catalog.json';
import type { BilingualFields } from '../types/pyxray';

export type Lang = 'en' | 'zh';

type CatalogShape = {
  subTags: Record<string, Record<Lang, string>>;
  threadStates: Record<string, Record<Lang, string>>;
  loopLabels: Record<string, Record<Lang, string>>;
  memoryPatterns: Record<string, Record<Lang, string>>;
  en: Record<string, string>;
  zh: Record<string, string>;
};

const CAT = catalog as CatalogShape;

export const LANG_STORAGE_KEY = 'pyxray_lang';

export function getInitialLang(): Lang {
  const auto =
    typeof navigator !== 'undefined' && navigator.language.toLowerCase().startsWith('zh') ? 'zh' : 'en';
  try {
    const saved = window.localStorage.getItem(LANG_STORAGE_KEY);
    return saved === 'en' || saved === 'zh' ? saved : auto;
  } catch {
    return auto;
  }
}

export function t(lang: Lang, key: string, vars?: Record<string, string | number>): string {
  const dict = CAT[lang] ?? CAT.en;
  let tpl = dict[key] ?? CAT.en[key] ?? key;
  if (vars) {
    for (const [k, v] of Object.entries(vars)) {
      tpl = tpl.replaceAll(`{${k}}`, String(v));
    }
  }
  return tpl;
}

export function pickText<T extends { i18n?: BilingualFields }>(
  lang: Lang,
  obj: T | null | undefined,
  field: string,
  fallback = '',
): string {
  if (!obj) return fallback;
  const localized = obj.i18n?.[lang]?.[field];
  if (typeof localized === 'string' && localized !== '') return localized;
  const raw = (obj as Record<string, unknown>)[field];
  return typeof raw === 'string' ? raw : fallback;
}

export function tStateLabel(lang: Lang, stateCode: number): string {
  const entry = CAT.threadStates[String(stateCode)];
  if (entry) return entry[lang] ?? entry.en;
  return t(lang, 'unknownState');
}

export function tLoopLabel(lang: Lang, stateCode: number): string {
  const key =
    stateCode === 5 || stateCode === 4 || stateCode === 2 || stateCode === 3 ? String(stateCode) : 'active';
  const entry = CAT.loopLabels[key];
  return entry ? (entry[lang] ?? entry.en) : '';
}

export function tSubTag(lang: Lang, rawTag: string): string {
  if (!rawTag) return '';
  const entry = CAT.subTags[rawTag];
  if (entry) return entry[lang] ?? entry.en;
  return rawTag;
}

export function tMemPattern(lang: Lang, code: string, fallback = ''): string {
  const entry = CAT.memoryPatterns[code];
  if (entry) return entry[lang] ?? entry.en;
  return fallback || code;
}
