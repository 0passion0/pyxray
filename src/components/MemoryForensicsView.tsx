import { useMemo, useState } from 'react';
import { ArrowUpRight } from 'lucide-react';
import type { MemoryConsumerItem, MemoryProfile } from '../types/pyxray';
import { useI18n } from '../utils/I18nContext';
import { tMemPattern } from '../utils/i18n';

interface MemoryForensicsViewProps {
  memory?: MemoryProfile;
  durationSec: number;
  onJumpToSnapshot?: (snapIdx: number) => void;
}

type ConsumerFilter = 'all' | 'accumulation' | 'duplicate_definition' | 'transient_spike' | 'other';

function patternStyle(code: string): { text: string; bar: string } {
  if (code === 'accumulation') return { text: 'text-rose-400', bar: 'bg-rose-500' };
  if (code === 'duplicate_definition') return { text: 'text-amber-400', bar: 'bg-amber-500' };
  if (code === 'transient_spike') return { text: 'text-blue-400', bar: 'bg-blue-400' };
  if (code === 'native_extension') return { text: 'text-violet-400', bar: 'bg-violet-400' };
  if (code === 'baseline_heap' || code === 'healthy' || code === 'baseline_master') {
    return { text: 'text-emerald-400', bar: 'bg-emerald-500' };
  }
  return { text: 'text-zinc-400', bar: 'bg-zinc-500' };
}

export function MemoryForensicsView({
  memory,
  durationSec,
  onJumpToSnapshot,
}: MemoryForensicsViewProps) {
  const { lang, t, pick } = useI18n();
  const [filter, setFilter] = useState<ConsumerFilter>('all');
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);

  const filteredConsumers = useMemo(() => {
    const list = memory?.consumers ?? [];
    if (filter === 'all') return list;
    if (filter === 'other') {
      return list.filter(
        (c) =>
          c.patternCode !== 'accumulation' &&
          c.patternCode !== 'duplicate_definition' &&
          c.patternCode !== 'transient_spike'
      );
    }
    return list.filter((c) => c.patternCode === filter);
  }, [memory, filter]);

  if (!memory || !memory.summary) {
    return (
      <div className="surface-card rounded-xl p-10 text-center text-sm text-zinc-500">
        {t('memUnavailable')}
      </div>
    );
  }

  const s = memory.summary;
  const timeline = memory.timeline ?? [];
  const categories = memory.categories ?? [];
  const processes = memory.processes ?? [];

  // SVG chart coordinates for 60s real memory trend
  const svgW = 680;
  const svgH = 224;
  const padL = 52;
  const padR = 16;
  const padT = 18;
  const padB = 30;
  const plotW = svgW - padL - padR;
  const plotH = svgH - padT - padB;

  const allVals = timeline.flatMap((pt) => [pt.rssMb, pt.pssMb, pt.ussMb]);
  const maxY = Math.max(20, Math.ceil((Math.max(...allVals, 10) * 1.12) / 10) * 10);
  const minY = Math.max(0, Math.floor((Math.min(...allVals, 0) * 0.85) / 10) * 10);
  const rangeY = Math.max(10, maxY - minY);

  const xFor = (i: number) =>
    timeline.length <= 1 ? padL : padL + (i / (timeline.length - 1)) * plotW;
  const yFor = (v: number) => padT + plotH - ((v - minY) / rangeY) * plotH;

  const buildPath = (getter: (pt: (typeof timeline)[number]) => number) =>
    timeline
      .map((pt, i) => `${i === 0 ? 'M' : 'L'}${xFor(i).toFixed(1)},${yFor(getter(pt)).toFixed(1)}`)
      .join(' ');

  const rssPath = buildPath((p) => p.rssMb);
  const pssPath = buildPath((p) => p.pssMb);
  const ussPath = buildPath((p) => p.ussMb);
  const pssArea =
    timeline.length > 1
      ? `${pssPath} L${xFor(timeline.length - 1).toFixed(1)},${(padT + plotH).toFixed(1)} L${padL.toFixed(1)},${(padT + plotH).toFixed(1)} Z`
      : '';

  const activePoint =
    hoverIdx !== null && timeline[hoverIdx] ? timeline[hoverIdx] : timeline[timeline.length - 1] ?? null;

  const isAccumOrBoth = s.dominantPattern === 'accumulation' || s.dominantPattern === 'accumulation_and_duplicate';
  const isDupOnly = s.dominantPattern === 'duplicate_definition';
  const verdictAccent = isAccumOrBoth
    ? 'text-rose-400'
    : isDupOnly
      ? 'text-amber-400'
      : 'text-emerald-400';

  const countBy = (code: ConsumerFilter) => {
    const list = memory.consumers ?? [];
    if (code === 'all') return list.length;
    if (code === 'other') {
      return list.filter(
        (c) =>
          c.patternCode !== 'accumulation' &&
          c.patternCode !== 'duplicate_definition' &&
          c.patternCode !== 'transient_spike'
      ).length;
    }
    return list.filter((c) => c.patternCode === code).length;
  };

  return (
    <section className="space-y-5">
      {/* Section 1: Real Physical Memory Verdict & PSS vs RSS Comparison Strip */}
      <div className="surface-card rounded-xl p-6 space-y-5">
        <div className="flex flex-col lg:flex-row lg:items-start lg:justify-between gap-6">
          <div className="space-y-1.5 max-w-2xl">
            <div className="flex flex-wrap items-center gap-x-2 text-xs text-zinc-400">
              <span className={`font-semibold ${verdictAccent}`}>{t('memVerdictBadge')}</span>
              <span className="text-zinc-600">·</span>
              <span>{pick(s, 'dataSource', s.dataSource)}</span>
            </div>
            <h2 className="font-display text-lg sm:text-xl font-semibold tracking-tight text-zinc-50">
              {pick(s, 'verdictHeadline', s.verdictHeadline)}
            </h2>
            <p className="text-sm leading-relaxed text-zinc-400">
              {pick(s, 'verdictDetail', s.verdictDetail)}
            </p>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-3 xl:grid-cols-5 divide-x divide-white/[0.08] shrink-0 self-start">
            <div className="px-4 first:pl-0">
              <div className="text-[11px] text-zinc-500 mb-0.5 whitespace-nowrap">{t('memKpiPss')}</div>
              <div className="font-mono tabular-nums text-lg font-semibold text-zinc-50 whitespace-nowrap">
                {s.realPssMb.toFixed(1)} MB
              </div>
              <div className="text-[11px] text-emerald-400/90 whitespace-nowrap">{t('memKpiPssSub')}</div>
            </div>

            <div className="px-4">
              <div className="text-[11px] text-zinc-500 mb-0.5 whitespace-nowrap">{t('memKpiRss')}</div>
              <div className="font-mono tabular-nums text-lg font-semibold text-zinc-300 whitespace-nowrap">
                {s.totalRssMb.toFixed(1)} MB
              </div>
              <div className="font-mono text-[11px] text-zinc-500 whitespace-nowrap">
                {t('memKpiRssSub', { pct: s.rssInflationPct.toFixed(1) })}
              </div>
            </div>

            <div className="px-4">
              <div className="text-[11px] text-zinc-500 mb-0.5 whitespace-nowrap">{t('memKpiUss')}</div>
              <div className="font-mono tabular-nums text-lg font-semibold text-zinc-100 whitespace-nowrap">
                {s.totalUssMb.toFixed(1)} MB
              </div>
              <div className="font-mono text-[11px] text-zinc-500 whitespace-nowrap">
                {t('memKpiUssSub', { mb: s.sharedCowSavedMb.toFixed(1) })}
              </div>
            </div>

            <div className="px-4">
              <div className="text-[11px] text-zinc-500 mb-0.5 whitespace-nowrap">
                {t('memKpiDelta', { sec: durationSec })}
              </div>
              <div
                className={`font-mono tabular-nums text-lg font-semibold whitespace-nowrap ${
                  s.windowDeltaMb >= 4 ? 'text-rose-400' : 'text-emerald-400'
                }`}
              >
                {s.windowDeltaMb >= 0 ? '+' : ''}
                {s.windowDeltaMb.toFixed(1)} MB
              </div>
              <div className="font-mono text-[11px] text-zinc-500 whitespace-nowrap">
                {s.growthRateMbPerMin >= 0 ? '+' : ''}
                {s.growthRateMbPerMin.toFixed(1)} MB/min
              </div>
            </div>

            <div className="px-4 last:pr-0">
              <div className="text-[11px] text-zinc-500 mb-0.5 whitespace-nowrap">{t('memKpiDup')}</div>
              <div
                className={`font-mono tabular-nums text-lg font-semibold whitespace-nowrap ${
                  s.duplicateWasteMb >= 20 ? 'text-amber-400' : 'text-zinc-200'
                }`}
              >
                {s.duplicateWasteMb.toFixed(1)} MB
              </div>
              <div className="font-mono text-[11px] text-zinc-500 whitespace-nowrap">
                {t('memKpiCowRate', { pct: s.cowEfficiencyPct.toFixed(1) })}
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Section 2: 60s Real Memory Trend Chart + Memory Composition Breakdown */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* Left: Trend Chart */}
        <div className="lg:col-span-7 surface-card rounded-xl overflow-hidden flex flex-col">
          <div className="px-5 py-3.5 border-b border-white/[0.06] flex flex-wrap items-center justify-between gap-3">
            <div>
              <h3 className="text-sm font-semibold text-zinc-100">
                {t('memTrendTitle', { sec: durationSec })}
              </h3>
              <p className="text-xs text-zinc-500 mt-0.5">
                {t('memTrendSub')}
              </p>
            </div>
            <div className="flex items-center gap-4 text-[11.5px] text-zinc-400">
              <span className="inline-flex items-center gap-1.5">
                <span className="w-3 h-0.5 bg-emerald-400 inline-block" />
                {t('memTrendPss')}
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="w-3 h-0.5 bg-rose-400 inline-block" />
                {t('memTrendUss')}
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="w-3 h-0.5 border-t border-dashed border-zinc-400 inline-block" />
                {t('memTrendRss')}
              </span>
            </div>
          </div>

          <div className="p-4 bg-[#0A0A0D] flex-1 flex flex-col justify-between">
            {timeline.length > 1 ? (
              <svg
                viewBox={`0 0 ${svgW} ${svgH}`}
                className="w-full h-auto block select-none"
                role="img"
                aria-label={t('memTrendAria')}
                onMouseLeave={() => setHoverIdx(null)}
              >
                <defs>
                  <linearGradient id="pssAreaGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#10B981" stopOpacity="0.22" />
                    <stop offset="100%" stopColor="#10B981" stopOpacity="0.01" />
                  </linearGradient>
                </defs>

                {/* Horizontal gridlines */}
                {[0, 0.25, 0.5, 0.75, 1].map((frac) => {
                  const val = minY + rangeY * frac;
                  const y = yFor(val);
                  return (
                    <g key={frac}>
                      <line
                        x1={padL}
                        y1={y}
                        x2={svgW - padR}
                        y2={y}
                        stroke="rgba(255,255,255,0.05)"
                        strokeWidth={1}
                      />
                      <text
                        x={padL - 8}
                        y={y + 3.5}
                        textAnchor="end"
                        fill="#71717A"
                        fontSize={10.5}
                        fontFamily="JetBrains Mono, monospace"
                      >
                        {Math.round(val)}M
                      </text>
                    </g>
                  );
                })}

                {/* X-axis labels */}
                {[0, 0.25, 0.5, 0.75, 1].map((frac) => {
                  const idx = Math.min(timeline.length - 1, Math.round(frac * (timeline.length - 1)));
                  const pt = timeline[idx];
                  if (!pt) return null;
                  return (
                    <text
                      key={frac}
                      x={xFor(idx)}
                      y={svgH - 8}
                      textAnchor={frac === 0 ? 'start' : frac === 1 ? 'end' : 'middle'}
                      fill="#71717A"
                      fontSize={10.5}
                      fontFamily="JetBrains Mono, monospace"
                    >
                      {(pt.t / 1000).toFixed(0)}s
                    </text>
                  );
                })}

                {/* Area & Lines */}
                <path d={pssArea} fill="url(#pssAreaGrad)" />
                <path
                  d={rssPath}
                  fill="none"
                  stroke="#71717A"
                  strokeWidth={1.3}
                  strokeDasharray="4 4"
                />
                <path d={pssPath} fill="none" stroke="#10B981" strokeWidth={2} />
                <path d={ussPath} fill="none" stroke="#F43F5E" strokeWidth={1.6} strokeOpacity={0.9} />

                {/* Interactive hover overlay strips */}
                {timeline.map((pt, i) => {
                  const cx = xFor(i);
                  const stepW = plotW / Math.max(1, timeline.length - 1);
                  const isHov = hoverIdx === i;
                  return (
                    <g key={pt.snapIdx}>
                      {isHov && (
                        <>
                          <line
                            x1={cx}
                            y1={padT}
                            x2={cx}
                            y2={padT + plotH}
                            stroke="rgba(255,255,255,0.45)"
                            strokeWidth={1}
                          />
                          <circle cx={cx} cy={yFor(pt.pssMb)} r={4} fill="#10B981" stroke="#09090B" strokeWidth={1.5} />
                          <circle cx={cx} cy={yFor(pt.ussMb)} r={3.5} fill="#F43F5E" stroke="#09090B" strokeWidth={1.5} />
                        </>
                      )}
                      <rect
                        x={cx - stepW / 2}
                        y={padT}
                        width={Math.max(6, stepW)}
                        height={plotH}
                        fill="transparent"
                        className="cursor-pointer"
                        onMouseEnter={() => setHoverIdx(i)}
                        onClick={() => onJumpToSnapshot?.(pt.snapIdx)}
                      />
                    </g>
                  );
                })}
              </svg>
            ) : (
              <div className="py-12 text-center text-xs text-zinc-500">{t('memTrendInsufficient')}</div>
            )}

            {/* Readout strip below chart */}
            {activePoint && (
              <div className="mt-3 pt-3 border-t border-white/[0.06] flex flex-wrap items-center justify-between gap-3 text-xs font-mono tabular-nums">
                <span className="text-zinc-400">
                  {t('memTimeLabel')} <strong className="text-zinc-100">T+{(activePoint.t / 1000).toFixed(1)}s</strong>
                </span>
                <div className="flex flex-wrap items-center gap-4">
                  <span className="text-emerald-400">
                    {t('memTrendPss')} <strong>{activePoint.pssMb.toFixed(1)} MB</strong>
                  </span>
                  <span className="text-rose-400">
                    {t('memTrendUss')} <strong>{activePoint.ussMb.toFixed(1)} MB</strong>
                  </span>
                  <span className="text-zinc-400">
                    {t('memTrendRss')} <strong className="text-zinc-200">{activePoint.rssMb.toFixed(1)} MB</strong>
                  </span>
                </div>
              </div>
            )}
          </div>
        </div>

        {/* Right: Memory Composition Breakdown */}
        <div className="lg:col-span-5 surface-card rounded-xl overflow-hidden flex flex-col">
          <div className="px-5 py-3.5 border-b border-white/[0.06]">
            <h3 className="text-sm font-semibold text-zinc-100">{t('memCompTitle')}</h3>
            <p className="text-xs text-zinc-500 mt-0.5">
              {t('memCompSub', { mb: s.realPssMb.toFixed(1) })}
            </p>
          </div>

          <div className="p-5 space-y-4 flex-1">
            {/* Horizontal Stacked Composition Bar */}
            <div className="h-3 w-full rounded-md bg-zinc-900 overflow-hidden flex gap-0.5">
              {categories.map((cat) => {
                const catName = pick(cat, 'name', cat.name);
                return (
                  <div
                    key={cat.patternCode + cat.name}
                    style={{ width: `${Math.max(2, cat.pct)}%`, backgroundColor: cat.color }}
                    title={`${catName}: ${cat.sizeMb} MB (${cat.pct}%)`}
                    className="h-full first:rounded-l-md last:rounded-r-md transition-opacity hover:opacity-90"
                  />
                );
              })}
            </div>

            {/* Category Rows */}
            <div className="space-y-3">
              {categories.map((cat) => {
                const catName = pick(cat, 'name', cat.name);
                const catDesc = pick(cat, 'description', cat.description);
                return (
                  <div key={cat.patternCode + cat.name} className="space-y-1">
                    <div className="flex items-center justify-between gap-3 text-xs">
                      <div className="flex items-center gap-2 min-w-0">
                        <span
                          className="w-2.5 h-2.5 rounded-[3px] shrink-0"
                          style={{ backgroundColor: cat.color }}
                        />
                        <span className="font-medium text-zinc-200 truncate">{catName}</span>
                      </div>
                      <div className="font-mono tabular-nums whitespace-nowrap shrink-0">
                        <span className="text-zinc-100 font-semibold">{cat.sizeMb.toFixed(1)} MB</span>
                        <span className="text-zinc-500 ml-2 w-11 inline-block text-right">
                          {cat.pct.toFixed(1)}%
                        </span>
                      </div>
                    </div>
                    <p className="text-[11.5px] text-zinc-500 pl-4.5 leading-snug">{catDesc}</p>
                  </div>
                );
              })}
            </div>
          </div>
        </div>
      </div>

      {/* Section 3: What Is Occupying Memory (Duplicate Definitions vs Accumulation vs Native/Buffers) */}
      <div className="surface-card rounded-xl overflow-hidden">
        <div className="px-5 py-3.5 border-b border-white/[0.06] flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-sm font-semibold text-zinc-100">
              {t('memConsTitle')}
            </h3>
            <p className="text-xs text-zinc-500 mt-0.5">
              {t('memConsSub')}
            </p>
          </div>

          <div
            className="inline-flex items-center rounded-lg border border-white/[0.08] bg-[#09090B] p-0.5"
            role="tablist"
            aria-label={t('memFilterAria')}
          >
            {(
              [
                ['all', t('memFilterAll')],
                ['accumulation', t('memFilterAccum')],
                ['duplicate_definition', t('memFilterDup')],
                ['transient_spike', t('memFilterSpike')],
                ['other', t('memFilterOther')],
              ] as [ConsumerFilter, string][]
            ).map(([code, label]) => (
              <button
                key={code}
                type="button"
                role="tab"
                aria-selected={filter === code}
                onClick={() => setFilter(code)}
                className={`px-2.5 py-1 rounded-md text-xs transition-colors whitespace-nowrap cursor-pointer ${
                  filter === code
                    ? 'bg-zinc-800 text-zinc-50 font-medium'
                    : 'text-zinc-400 hover:text-zinc-200'
                }`}
              >
                {label}
                <span className="ml-1 font-mono text-[10.5px] text-zinc-500">{countBy(code)}</span>
              </button>
            ))}
          </div>
        </div>

        <div className="divide-y divide-white/[0.055]">
          {filteredConsumers.length === 0 ? (
            <div className="p-8 text-center text-xs text-zinc-500">{t('memNoMatchCons')}</div>
          ) : (
            filteredConsumers.map((item: MemoryConsumerItem) => {
              const st = patternStyle(item.patternCode);
              const barW = Math.max(4, Math.min(100, item.pct));
              const patternText = pick(item, 'patternLabel', tMemPattern(lang, item.patternCode, item.patternLabel));
              const itemName = pick(item, 'name', item.name);
              const itemLoc = pick(item, 'location', item.location);
              const itemOwner = pick(item, 'owner', item.owner);
              const itemEvidence = pick(item, 'evidence', item.evidence);
              const itemSuggestion = pick(item, 'suggestion', item.suggestion);

              return (
                <div
                  key={item.id}
                  className="p-5 hover:bg-white/[0.015] transition-colors flex flex-col lg:flex-row lg:items-start justify-between gap-5"
                >
                  <div className="space-y-2 flex-1 min-w-0">
                    <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                      <span className={`text-xs font-semibold whitespace-nowrap ${st.text}`}>
                        {patternText}
                      </span>
                      <span className="text-zinc-700">·</span>
                      <h4 className="text-[13.5px] font-semibold text-zinc-100">{itemName}</h4>
                    </div>

                    <div className="flex flex-wrap items-center gap-x-3 gap-y-1 font-mono text-[11.5px] text-zinc-400">
                      <span>{itemLoc}</span>
                      <span className="text-zinc-700">·</span>
                      <span className="text-zinc-500">{t('memOwnerPrefix')}{itemOwner}</span>
                    </div>

                    <p className="text-xs leading-relaxed text-zinc-400">{itemEvidence}</p>

                    <p className="text-xs text-zinc-300/90">
                      <span className="text-zinc-500">{t('memAdvicePrefix')}</span>
                      {itemSuggestion}
                    </p>
                  </div>

                  {/* Right: Numeric Footprint + Proportion Bar */}
                  <div className="lg:w-48 shrink-0 flex flex-row lg:flex-col items-center lg:items-end justify-between gap-2 pt-0.5">
                    <div className="text-left lg:text-right font-mono tabular-nums">
                      <div className="text-base font-semibold text-zinc-50">
                        {item.sizeMb.toFixed(1)} MB
                      </div>
                      <div className="text-[11px] text-zinc-500">
                        {t('memShareLabel', { pct: item.pct.toFixed(1) })}
                        {item.deltaMb > 0 && (
                          <span className="ml-1.5 text-rose-400 font-semibold">
                            (+{item.deltaMb.toFixed(1)} MB)
                          </span>
                        )}
                      </div>
                    </div>

                    <div className="w-32 lg:w-full h-1.5 rounded-full bg-zinc-800/90 overflow-hidden">
                      <div
                        className={`h-full rounded-full ${st.bar}`}
                        style={{ width: `${barW}%` }}
                      />
                    </div>
                  </div>
                </div>
              );
            })
          )}
        </div>
      </div>

      {/* Section 4: Per-Process Real Memory Matrix (Master -> Workers) */}
      <div className="surface-card rounded-xl overflow-hidden">
        <div className="px-5 py-3.5 border-b border-white/[0.06] flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-semibold text-zinc-100">
              {t('memMatrixTitle')}
            </h3>
            <p className="text-xs text-zinc-500 mt-0.5">
              {t('memMatrixSub')}
            </p>
          </div>
          {onJumpToSnapshot && timeline.length > 0 && (
            <button
              type="button"
              onClick={() => onJumpToSnapshot(timeline[timeline.length - 1].snapIdx)}
              className="inline-flex items-center gap-1 text-xs font-medium text-zinc-300 hover:text-white cursor-pointer whitespace-nowrap"
            >
              {t('memJumpPeak')}
              <ArrowUpRight className="w-3.5 h-3.5" />
            </button>
          )}
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="bg-[#0D0D10] text-zinc-500 border-b border-white/[0.06]">
                <th className="py-3 px-5 font-medium">{t('colProcRole')}</th>
                <th className="py-3 px-4 font-medium text-right">{t('colApparentRss')}</th>
                <th className="py-3 px-4 font-medium text-right">{t('colTruePss')}</th>
                <th className="py-3 px-4 font-medium text-right">{t('colPrivateUss')}</th>
                <th className="py-3 px-4 font-medium text-right">{t('colSharedPages')}</th>
                <th className="py-3 px-4 font-medium text-right">{t('colCowRatio')}</th>
                <th className="py-3 px-4 font-medium text-right">{t('colWindowDelta')}</th>
                <th className="py-3 px-5 font-medium text-right">{t('colMemPattern')}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/[0.05] font-mono tabular-nums">
              {processes.map((p) => {
                const st = patternStyle(p.patternCode);
                const procPattern = pick(p, 'patternLabel', tMemPattern(lang, p.patternCode, p.patternLabel));
                return (
                  <tr key={p.pid} className="hover:bg-white/[0.02] transition-colors">
                    <td className="py-3 px-5">
                      <div className="font-semibold text-zinc-100">
                        [{p.role}] PID {p.pid}
                      </div>
                      <div className="text-[11px] text-zinc-500 truncate max-w-xs" title={p.cmdline}>
                        {p.cmdline}
                      </div>
                    </td>
                    <td className="py-3 px-4 text-right text-zinc-400">{p.rssMb.toFixed(1)} MB</td>
                    <td className="py-3 px-4 text-right font-semibold text-zinc-50">
                      {p.pssMb.toFixed(1)} MB
                    </td>
                    <td className="py-3 px-4 text-right text-zinc-300">{p.ussMb.toFixed(1)} MB</td>
                    <td className="py-3 px-4 text-right text-zinc-400">{p.sharedMb.toFixed(1)} MB</td>
                    <td
                      className={`py-3 px-4 text-right ${
                        p.role === 'Worker' && p.cowRatioPct < 28 ? 'text-amber-400 font-semibold' : 'text-zinc-300'
                      }`}
                    >
                      {p.cowRatioPct.toFixed(1)}%
                    </td>
                    <td
                      className={`py-3 px-4 text-right font-semibold ${
                        p.deltaMb >= 4 ? 'text-rose-400' : 'text-zinc-400'
                      }`}
                    >
                      {p.deltaMb >= 0 ? '+' : ''}
                      {p.deltaMb.toFixed(1)} MB
                    </td>
                    <td className={`py-3 px-5 text-right font-sans font-medium ${st.text}`}>
                      {procPattern}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  );
}
