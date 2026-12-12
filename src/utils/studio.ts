import type { PyXrayReportPayload as Report, Session } from '../types/pyxray';
import { useI18n } from './I18nContext';

export function useText() {
  const { lang } = useI18n();
  return (zh: string, en: string) => (lang === 'zh' ? zh : en);
}

export function stored<T>(name: string, fallback: T): T {
  try {
    return JSON.parse(localStorage.getItem('px.' + name) ?? 'null') ?? fallback;
  } catch {
    return fallback;
  }
}
export function remember(name: string, value: unknown) {
  try {
    localStorage.setItem('px.' + name, JSON.stringify(value));
  } catch {
    /* unavailable in some file viewers */
  }
}

export const token = document.querySelector<HTMLMetaElement>('meta[name="session"]')?.content ?? '';
export const offline = document.getElementById('pyxray-data');
export async function request(path: string, method = 'GET', data?: unknown) {
  const res = await fetch('/api/v1/' + path, {
    method,
    headers: { 'X-Pyxray': token, 'Content-Type': 'application/json' },
    body: data === undefined ? undefined : typeof data === 'string' ? data : JSON.stringify(data),
  });
  if (!res.ok) {
    const detail = (await res.json().catch(() => ({}))).detail;
    throw Error(typeof detail === 'string' ? detail : String(res.status));
  }
  return res;
}
export async function api<T>(path: string, method = 'GET', data?: unknown): Promise<T> {
  return (await request(path, method, data)).json();
}
export type Message = { status: Session; full?: Report; delta?: Report; sourceKeys?: string[] };

export function merge(prev: Report | null, msg: Message): Report | null {
  if (msg.full) return msg.full;
  const d = msg.delta;
  if (!prev || !d) return prev;
  const start = d.meta.startTimeMs;
  const retained = prev.snapshots
    .filter((s) => s.ts >= start)
    .map((s) => (s.ts - start === s.t ? s : { ...s, t: s.ts - start }));
  const sources = Object.fromEntries(
    (msg.sourceKeys || []).map((k) => [k, d.sources?.[k] ?? prev.sources?.[k] ?? '']),
  );
  return { ...prev, ...d, sources, snapshots: retained.concat(d.snapshots) };
}
export const clamp = (n: number, a: number, b: number) => Math.min(b, Math.max(a, n));
export const seconds = (t: number) => (t / 1000).toFixed(2) + 's';
export const metric = (n?: number | null) => (n == null ? '—' : n.toFixed(1));
