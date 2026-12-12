import { useMemo, useState } from 'react';
import { ArrowUpRight, RotateCcw } from 'lucide-react';
import type { PyXrayReportPayload } from '../types/pyxray';
import { useI18n } from '../utils/I18nContext';
import { tSubTag } from '../utils/i18n';
import { CATEGORY_COLORS, buildFlamegraphCells } from '../utils/replayEngine';

interface FlamegraphViewProps {
  payload: PyXrayReportPayload;
  onInspectFunction: (file: string, funcName: string, line: number) => void;
}

export function FlamegraphView({ payload, onInspectFunction }: FlamegraphViewProps) {
  const { lang, t } = useI18n();
  const [rootFilter, setRootFilter] = useState('');
  const [hideSystemLibs, setHideSystemLibs] = useState(true);

  const { cells, maxDepth, totalSamples } = useMemo(
    () => buildFlamegraphCells(payload, rootFilter, lang, hideSystemLibs),
    [payload, rootFilter, lang, hideSystemLibs],
  );

  const visibleHotspots = useMemo(() => {
    const all = payload.diagnostics.hotspots;
    if (!hideSystemLibs) return all;
    const isLibCategory = (cat: string) =>
      cat === 'Framework' ||
      cat === '框架处理' ||
      cat === 'Stdlib / 3rd-Party' ||
      cat === '标准库/第三方库' ||
      cat === 'Idle Wait' ||
      cat === '空闲等待';
    const appFocused = all.filter((h) => !isLibCategory(h.category));
    return appFocused.length > 0 ? appFocused : all;
  }, [payload.diagnostics.hotspots, hideSystemLibs]);

  const svgW = 1140;
  const rowH = 28;
  const svgH = Math.max(110, (maxDepth + 1) * rowH + 18);

  return (
    <div className="space-y-5">
      <section className="surface-card rounded-xl overflow-hidden">
        <div className="px-5 py-3.5 border-b border-white/[0.06] flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-sm font-semibold text-zinc-100">
              {t('flameTitle', { sec: payload.meta.durationSec })}
            </h2>
            <p className="text-xs text-zinc-500 mt-0.5">
              {t('flameSub', { n: totalSamples })}
              {rootFilter ? t('flameFocused', { fn: rootFilter }) : ''}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <label className="inline-flex items-center gap-1.5 text-xs text-zinc-300 hover:text-zinc-100 cursor-pointer select-none whitespace-nowrap">
              <input
                type="checkbox"
                checked={hideSystemLibs}
                onChange={(e) => setHideSystemLibs(e.target.checked)}
                className="rounded border-zinc-700 bg-zinc-900 accent-zinc-100 cursor-pointer"
              />
              {t('flameAppOnly')}
            </label>
            {rootFilter && (
              <button
                type="button"
                onClick={() => setRootFilter('')}
                className="inline-flex items-center gap-1.5 rounded-lg border border-white/[0.08] bg-[#18181B] hover:bg-zinc-800 px-3 py-1.5 text-xs text-zinc-200 cursor-pointer whitespace-nowrap shrink-0"
              >
                <RotateCcw className="w-3.5 h-3.5" />
                {t('flameResetZoom')}
              </button>
            )}
          </div>
        </div>

        <div className="overflow-x-auto bg-[#0A0A0D] p-4">
          {totalSamples === 0 ? (
            <div className="py-12 text-center text-xs text-zinc-500">{t('flameEmpty')}</div>
          ) : (
            <svg
              viewBox={`0 0 ${svgW} ${svgH}`}
              className="w-full min-w-[760px] h-auto block"
              role="img"
              aria-label={t('flameAria')}
            >
              {cells.map((cell) => {
                const x = (cell.xPct / 100) * svgW;
                const w = Math.max(3, (cell.wPct / 100) * svgW - 2);
                const y = svgH - (cell.depth + 1) * rowH - 6;
                const fill = cell.depth === 0 ? '#18181B' : (CATEGORY_COLORS[cell.category] ?? '#3F3F46');
                const maxChars = Math.floor((w - 14) / 7.8);
                const label =
                  maxChars >= 5
                    ? cell.name.length > maxChars
                      ? `${cell.name.slice(0, maxChars - 1)}…`
                      : cell.name
                    : '';

                return (
                  <g
                    key={cell.key}
                    onClick={() => {
                      if (cell.func) {
                        setRootFilter(cell.func);
                        onInspectFunction(cell.file, cell.func, cell.line);
                      }
                    }}
                    className="cursor-pointer transition-opacity hover:opacity-90"
                  >
                    <title>{t('flameTooltipSamples', { name: cell.name, n: cell.value })}</title>
                    <rect
                      x={x}
                      y={y}
                      width={w}
                      height={rowH - 4}
                      rx={4}
                      fill={fill}
                      fillOpacity={cell.depth === 0 ? 1 : 0.88}
                      stroke="rgba(255,255,255,0.08)"
                      strokeWidth="0.75"
                    />
                    {label && (
                      <text
                        x={x + 7}
                        y={y + 16}
                        fill="#FAFAFA"
                        fontSize="11"
                        fontFamily="JetBrains Mono, monospace"
                      >
                        {label}
                      </text>
                    )}
                  </g>
                );
              })}
            </svg>
          )}
        </div>
      </section>

      <section className="surface-card rounded-xl overflow-hidden">
        <div className="px-5 py-3.5 border-b border-white/[0.06] flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-sm font-semibold text-zinc-100">{t('hotspotsTitle')}</h2>
            {hideSystemLibs && <p className="text-xs text-zinc-500 mt-0.5">{t('hotspotsAppFocused')}</p>}
          </div>
          <label className="inline-flex items-center gap-1.5 text-xs text-zinc-400 hover:text-zinc-200 cursor-pointer select-none whitespace-nowrap">
            <input
              type="checkbox"
              checked={!hideSystemLibs}
              onChange={(e) => setHideSystemLibs(!e.target.checked)}
              className="rounded border-zinc-700 bg-zinc-900 accent-zinc-100 cursor-pointer"
            />
            {t('hotspotsShowLibs')}
          </label>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="border-b border-white/[0.06] text-zinc-500 bg-[#0D0D10]">
                <th className="py-2.5 pl-5 pr-4 font-medium">{t('colFuncLoc')}</th>
                <th className="py-2.5 px-4 font-medium">{t('colLayer')}</th>
                <th className="py-2.5 px-4 font-medium text-right">{t('colSelf')}</th>
                <th className="py-2.5 px-4 font-medium text-right">{t('colTotal')}</th>
                <th className="py-2.5 px-4 font-medium text-right w-44">{t('colActivePct')}</th>
                <th className="py-2.5 pl-4 pr-5 font-medium text-right">{t('colAction')}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/[0.05]">
              {visibleHotspots.length === 0 ? (
                <tr>
                  <td colSpan={6} className="py-10 text-center text-zinc-500">
                    {hideSystemLibs ? t('hotspotsEmptyApp') : t('noHotspots')}
                  </td>
                </tr>
              ) : (
                visibleHotspots.map((h) => (
                  <tr
                    key={`${h.file}:${h.func}:${h.line}`}
                    className="hover:bg-white/[0.02] transition-colors"
                  >
                    <td className="py-3 pl-5 pr-4 font-mono">
                      <div className="font-semibold text-zinc-100">{h.func}()</div>
                      <div className="text-zinc-500 text-[11px]">
                        {h.file}:{h.line}
                      </div>
                    </td>
                    <td className="py-3 px-4 text-zinc-400 whitespace-nowrap">
                      {tSubTag(lang, h.subTag || h.category)}
                    </td>
                    <td className="py-3 px-4 font-mono tabular-nums text-right text-zinc-400">
                      {h.selfSamples}
                    </td>
                    <td className="py-3 px-4 font-mono tabular-nums text-right text-zinc-300">
                      {h.totalSamples}
                    </td>
                    <td className="py-3 px-4">
                      <div className="flex items-center justify-end gap-2.5">
                        <div className="w-20 h-1.5 rounded-full bg-zinc-800 overflow-hidden">
                          <div
                            className="h-full rounded-full bg-zinc-200"
                            style={{ width: `${Math.max(4, Math.min(100, h.pct))}%` }}
                          />
                        </div>
                        <span className="font-mono tabular-nums font-semibold text-zinc-100 w-11 text-right">
                          {h.pct.toFixed(1)}%
                        </span>
                      </div>
                    </td>
                    <td className="py-3 pl-4 pr-5 text-right whitespace-nowrap">
                      <button
                        type="button"
                        onClick={() => onInspectFunction(h.file, h.func, h.line)}
                        className="inline-flex items-center gap-0.5 text-zinc-300 hover:text-white cursor-pointer"
                      >
                        {t('btnInspect')}
                        <ArrowUpRight className="w-3.5 h-3.5 text-zinc-500" />
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
