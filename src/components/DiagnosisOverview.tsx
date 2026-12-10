import { ArrowUpRight } from 'lucide-react';
import type { DiagnosticSummary, MemorySummary, ReportMeta } from '../types/pyxray';
import { useI18n } from '../utils/I18nContext';

interface DiagnosisOverviewProps {
  meta: ReportMeta;
  diagnostics: DiagnosticSummary;
  memorySummary?: MemorySummary;
  onJumpToThread?: (threadKey: string) => void;
  onOpenMemory?: () => void;
}

export function DiagnosisOverview({
  meta,
  diagnostics,
  memorySummary,
  onJumpToThread,
  onOpenMemory,
}: DiagnosisOverviewProps) {
  const { t, pick } = useI18n();
  const isCritical = diagnostics.healthLevel === 'critical';
  const isWarning = diagnostics.healthLevel === 'warning';

  const healthLabel = isCritical
    ? t('healthCritical')
    : isWarning
      ? t('healthWarning')
      : t('healthHealthy');

  const healthColor = isCritical
    ? 'text-rose-400'
    : isWarning
      ? 'text-amber-400'
      : 'text-emerald-400';

  const ambientGlow = isCritical
    ? 'radial-gradient(620px 180px at 8% 0%, rgba(244, 63, 94, 0.085), transparent 72%)'
    : isWarning
      ? 'radial-gradient(620px 180px at 8% 0%, rgba(245, 158, 11, 0.075), transparent 72%)'
      : 'radial-gradient(620px 180px at 8% 0%, rgba(16, 185, 129, 0.075), transparent 72%)';

  const criticalCount = diagnostics.findings.filter((f) => f.severity === 'critical').length;
  const comp = meta.compressionStats;
  const savedPct = comp.rawFrameRefs > 0
    ? ((1 - comp.uniqueFrames / comp.rawFrameRefs) * 100).toFixed(1)
    : '0.0';

  const headline = pick(diagnostics, 'summaryHeadline', diagnostics.summaryHeadline);
  const plainSummary = pick(diagnostics, 'plainSummary', diagnostics.plainSummary);

  return (
    <section className="space-y-4">
      {/* Editorial Hero Verdict + Unboxed KPI Strip */}
      <div
        className="surface-card rounded-xl p-6 relative overflow-hidden"
        style={{ backgroundImage: ambientGlow }}
      >
        <div className="flex flex-col lg:flex-row lg:items-start lg:justify-between gap-6">
          {/* Left: Service Identity & Diagnostic Conclusion */}
          <div className="space-y-2 max-w-3xl">
            <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1 text-xs text-zinc-400">
              <span className={`font-semibold ${healthColor}`}>{healthLabel}</span>
              <span aria-hidden="true" className="text-zinc-600">·</span>
              <span className="text-zinc-300">{meta.framework}</span>
              <span aria-hidden="true" className="text-zinc-600">·</span>
              <span>{meta.serverType}</span>
              <span aria-hidden="true" className="text-zinc-600">·</span>
              <span>{t('autoDiscovery', { mode: meta.discoveryMode })}</span>
              <span aria-hidden="true" className="text-zinc-600">·</span>
              <span className="font-mono">Python {meta.pythonVersion}</span>
            </div>

            <h1 className="font-display text-xl sm:text-2xl font-semibold tracking-tight text-zinc-50 text-balance">
              {meta.serviceName} — {headline}
            </h1>

            <p className="text-sm leading-relaxed text-zinc-400">
              {plainSummary}
            </p>
          </div>

          {/* Right: Unboxed Typographic Metric Strip */}
          <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-2 xl:grid-cols-4 divide-x divide-white/[0.08] shrink-0 self-start pt-1">
            <div className="px-4 first:pl-0">
              <div className="text-[11px] text-zinc-500 mb-0.5 whitespace-nowrap">{t('kpiWindow')}</div>
              <div className="font-mono tabular-nums text-lg font-semibold text-zinc-100 whitespace-nowrap">
                {meta.durationSec}s
              </div>
              <div className="font-mono text-[11px] text-zinc-500 whitespace-nowrap">
                {t('kpiSnapshots', { n: meta.totalSnapshots })}
              </div>
            </div>

            <div className="px-4">
              <div className="text-[11px] text-zinc-500 mb-0.5 whitespace-nowrap">{t('kpiProcThread')}</div>
              <div className="font-mono tabular-nums text-lg font-semibold text-zinc-100 whitespace-nowrap">
                {meta.processCount} / {meta.totalThreadCount}
              </div>
              <div className="text-[11px] text-zinc-500 whitespace-nowrap">
                {t('kpiFullTree')}
              </div>
            </div>

            <div className="px-4">
              <div className="text-[11px] text-zinc-500 mb-0.5 whitespace-nowrap">{t('kpiCritAlerts')}</div>
              <div className={`font-mono tabular-nums text-lg font-semibold whitespace-nowrap ${criticalCount > 0 ? 'text-rose-400' : 'text-emerald-400'}`}>
                {t('kpiCritCount', { n: criticalCount })}
              </div>
              <div className="text-[11px] text-zinc-500 whitespace-nowrap">
                {t('kpiTotalFindings', { n: diagnostics.findings.length })}
              </div>
            </div>

            <div className="px-4 last:pr-0">
              {memorySummary ? (
                <>
                  <div className="text-[11px] text-zinc-500 mb-0.5 whitespace-nowrap">{t('kpiRealPss')}</div>
                  <div className="font-mono tabular-nums text-lg font-semibold text-zinc-100 whitespace-nowrap">
                    {memorySummary.realPssMb.toFixed(1)} MB
                  </div>
                  <div className="font-mono text-[11px] text-zinc-500 whitespace-nowrap">
                    {t('kpiApparentRss', { val: memorySummary.totalRssMb.toFixed(0) })}
                    {memorySummary.windowDeltaMb >= 2 && (
                      <span className="text-rose-400 ml-1">+{memorySummary.windowDeltaMb.toFixed(1)}M</span>
                    )}
                  </div>
                </>
              ) : (
                <>
                  <div className="text-[11px] text-zinc-500 mb-0.5 whitespace-nowrap">{t('kpiFrameDedup')}</div>
                  <div className="font-mono tabular-nums text-lg font-semibold text-zinc-100 whitespace-nowrap">
                    {savedPct}%
                  </div>
                  <div className="font-mono text-[11px] text-zinc-500 whitespace-nowrap">
                    {comp.uniqueFrames}/{comp.rawFrameRefs}
                  </div>
                </>
              )}
            </div>
          </div>
        </div>

        {/* Refined Findings Row */}
        {diagnostics.findings.length > 0 && (
          <div className="mt-5 pt-5 border-t border-white/[0.07] grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3.5">
            {diagnostics.findings.slice(0, 6).map((finding) => {
              const isCrit = finding.severity === 'critical';
              const isWarn = finding.severity === 'warning';
              const barColor = isCrit
                ? 'bg-rose-500'
                : isWarn
                  ? 'bg-amber-500'
                  : 'bg-emerald-500';
              const sevColor = isCrit
                ? 'text-rose-400'
                : isWarn
                  ? 'text-amber-400'
                  : 'text-emerald-400';
              const sevText = isCrit ? t('sevCritical') : isWarn ? t('sevWarning') : t('sevInfo');
              const fTitle = pick(finding, 'title', finding.title);
              const fDetail = pick(finding, 'detail', finding.detail);
              const fSuggestion = pick(finding, 'suggestion', finding.suggestion);

              return (
                <article
                  key={finding.id}
                  className="rounded-lg border border-white/[0.07] bg-[#0B0B0E]/90 hover:border-white/[0.14] transition-colors p-4 flex flex-col justify-between gap-3"
                >
                  <div className="space-y-2">
                    <div className="flex items-start justify-between gap-3">
                      <h2 className="text-[13px] font-semibold text-zinc-100 leading-snug">
                        {fTitle}
                      </h2>
                      <span className={`font-mono tabular-nums text-xs font-semibold whitespace-nowrap shrink-0 ${sevColor}`}>
                        {sevText}
                        {finding.ratioPct > 0 ? ` · ${finding.ratioPct}%` : ''}
                      </span>
                    </div>

                    {/* Impact Proportion Bar */}
                    {finding.ratioPct > 0 && (
                      <div className="h-1 w-full rounded-full bg-zinc-800/90 overflow-hidden">
                        <div
                          className={`h-full rounded-full ${barColor}`}
                          style={{ width: `${Math.max(4, Math.min(100, finding.ratioPct))}%` }}
                        />
                      </div>
                    )}

                    <p className="text-xs leading-relaxed text-zinc-400">
                      {fDetail}
                    </p>
                  </div>

                  <div className="pt-2.5 border-t border-white/[0.06] flex items-center justify-between gap-2 text-[11.5px]">
                    <p
                      className="text-zinc-300/90 truncate"
                      title={`${t('adviceTooltipPrefix')}${fSuggestion}`}
                    >
                      <span className="text-zinc-500">{t('advicePrefix')}</span>
                      {fSuggestion}
                    </p>
                    {finding.affectedThread && onJumpToThread ? (
                      <button
                        type="button"
                        onClick={() => onJumpToThread(finding.affectedThread!)}
                        className="inline-flex items-center gap-0.5 font-medium text-zinc-100 hover:text-white whitespace-nowrap shrink-0 cursor-pointer"
                      >
                        {t('btnLocate')}
                        <ArrowUpRight className="w-3.5 h-3.5 text-zinc-400" />
                      </button>
                    ) : (finding.category === 'memory_accumulation' || finding.category === 'memory_duplication') &&
                      onOpenMemory ? (
                      <button
                        type="button"
                        onClick={onOpenMemory}
                        className="inline-flex items-center gap-0.5 font-medium text-zinc-100 hover:text-white whitespace-nowrap shrink-0 cursor-pointer"
                      >
                        {t('btnMemForensics')}
                        <ArrowUpRight className="w-3.5 h-3.5 text-zinc-400" />
                      </button>
                    ) : null}
                  </div>
                </article>
              );
            })}
          </div>
        )}
      </div>
    </section>
  );
}
