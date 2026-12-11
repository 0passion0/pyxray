import { useState } from 'react';
import { ChevronDown, ChevronRight, Search } from 'lucide-react';
import type { PyXrayReportPayload } from '../types/pyxray';
import { useI18n } from '../utils/I18nContext';
import { tSubTag } from '../utils/i18n';
import {
  type FilteredProcessView,
  type FilteredThreadView,
  filterProcessTree,
  formatSec,
  isSystemOrPipFrame,
  pickPrimaryUserFrame,
} from '../utils/replayEngine';

interface ProcessStackTreeProps {
  payload: PyXrayReportPayload;
  currentIndex: number;
  searchQuery: string;
  activeOnly: boolean;
  businessOnly: boolean;
  selectedThreadKey: string | null;
  onSelectThread: (threadKey: string) => void;
  onSearchChange: (value: string) => void;
  onActiveOnlyChange: (value: boolean) => void;
  onBusinessOnlyChange: (value: boolean) => void;
}

function stateTextColor(stateCode: number): string {
  if (stateCode === 0) return 'text-emerald-400';
  if (stateCode === 1) return 'text-amber-400';
  if (stateCode === 2 || stateCode === 4 || stateCode === 5) return 'text-rose-400';
  return 'text-zinc-500';
}

function stateSwatchColor(stateCode: number): string {
  if (stateCode === 0) return 'bg-emerald-500';
  if (stateCode === 1) return 'bg-amber-500';
  if (stateCode === 2 || stateCode === 4 || stateCode === 5) return 'bg-rose-500';
  return 'bg-zinc-600';
}

function frameRowSurface(category: number, isChanged: boolean): string {
  let base = 'text-zinc-400 hover:bg-white/[0.025]';
  if (category === 0) base = 'bg-emerald-500/[0.08] text-zinc-100';
  else if (category === 1) base = 'text-blue-200/90 hover:bg-white/[0.025]';
  else if (category === 2 || category === 3) base = 'bg-amber-500/[0.08] text-amber-100';
  else if (category === 4) base = 'bg-rose-500/[0.11] text-rose-100';
  return `${base} ${isChanged ? 'ring-1 ring-white/35' : ''}`;
}

function categorySwatch(category: number): string {
  if (category === 0) return 'bg-emerald-400';
  if (category === 1) return 'bg-blue-400';
  if (category === 2 || category === 3) return 'bg-amber-400';
  if (category === 4) return 'bg-rose-400';
  return 'bg-zinc-600';
}

export function ProcessStackTree({
  payload,
  currentIndex,
  searchQuery,
  activeOnly,
  businessOnly,
  selectedThreadKey,
  onSelectThread,
  onSearchChange,
  onActiveOnlyChange,
  onBusinessOnlyChange,
}: ProcessStackTreeProps) {
  const { lang, t } = useI18n();
  const [expandedStdlib, setExpandedStdlib] = useState<Record<string, boolean>>({});
  const [viewMode, setViewMode] = useState<'split' | 'all'>('split');

  const snap = payload.snapshots[currentIndex];
  const filteredProcs = filterProcessTree(payload, currentIndex, {
    searchQuery,
    activeOnly,
    businessOnly,
  }, lang);

  const toggleStdlib = (threadKey: string) => {
    setExpandedStdlib((prev) => ({ ...prev, [threadKey]: !prev[threadKey] }));
  };

  // Resolve currently focused thread for split IDE pane
  let focusedPair: { proc: FilteredProcessView; thread: FilteredThreadView } | null = null;
  for (const pv of filteredProcs) {
    for (const tv of pv.threads) {
      if (tv.thread.key === selectedThreadKey) {
        focusedPair = { proc: pv, thread: tv };
        break;
      }
    }
    if (focusedPair) break;
  }
  if (!focusedPair && filteredProcs.length > 0) {
    // Prefer first active/blocking thread, fallback to very first thread
    for (const pv of filteredProcs) {
      const interesting = pv.threads.find((t) => t.stateCode !== 3);
      if (interesting) {
        focusedPair = { proc: pv, thread: interesting };
        break;
      }
    }
    if (!focusedPair && filteredProcs[0].threads.length > 0) {
      focusedPair = { proc: filteredProcs[0], thread: filteredProcs[0].threads[0] };
    }
  }

  const renderStackList = (thView: FilteredThreadView) => {
    const isExpanded = !!expandedStdlib[thView.thread.key];
    const hasBizOrCause = thView.frames.some(
      (f) => f.category === 0 || f.category === 2 || f.category === 3 || f.category === 4
    );
    const visibleFrames = [];
    let collapsedCount = 0;

    for (let idx = 0; idx < thView.frames.length; idx++) {
      const fr = thView.frames[idx];
      // By default collapse redundant Python stdlib, pip, framework wrappers, and idle frames
      // whenever the stack contains user application code or direct blocking causes.
      const isLowLevel =
        !businessOnly &&
        isSystemOrPipFrame(fr) &&
        (hasBizOrCause || idx > 0);
      if (isLowLevel && !isExpanded) {
        collapsedCount += 1;
        continue;
      }
      visibleFrames.push({ fr, depth: idx });
    }

    return (
      <div>
        {visibleFrames.length === 0 ? (
          <div className="py-6 text-center font-mono text-xs text-zinc-500">
            {t('noBizFrames')}
          </div>
        ) : (
          <ol className="space-y-1">
            {visibleFrames.map(({ fr, depth }) => {
              const isChanged = thView.changedFrameIds.has(fr.id);
              const parts = fr.file.split('/');
              const fileName = parts.pop() || fr.file;
              const dirPrefix = parts.length > 0 ? `${parts.join('/')}/` : '';

              return (
                <li
                  key={`${thView.thread.key}-${depth}-${fr.id}`}
                  className={`flex items-baseline justify-between gap-4 rounded-md px-3 py-2 text-xs transition-colors ${frameRowSurface(
                    fr.category,
                    isChanged
                  )}`}
                >
                  <div className="flex items-baseline gap-3 min-w-0">
                    <span className="font-mono text-[11px] text-zinc-600 select-none w-5 shrink-0">
                      #{String(depth).padStart(2, '0')}
                    </span>
                    <span
                      className={`w-1.5 h-1.5 rounded-[2px] shrink-0 self-center ${categorySwatch(
                        fr.category
                      )}`}
                      aria-hidden="true"
                    />
                    <div className="font-mono min-w-0 break-all">
                      <span className="font-semibold text-zinc-50">{fr.func}()</span>
                      <span className="ml-2.5 text-zinc-500">{dirPrefix}</span>
                      <span className="text-zinc-300">{fileName}</span>
                      <span className="text-zinc-500">:{fr.line}</span>
                      {isChanged && (
                        <span className="ml-2 font-sans text-[11px] font-medium text-zinc-100 underline decoration-zinc-400 underline-offset-2">
                          {t('changedFrame')}
                        </span>
                      )}
                    </div>
                  </div>
                  <span className="text-[11px] text-zinc-500 whitespace-nowrap shrink-0">
                    {tSubTag(lang, fr.subTag)}
                  </span>
                </li>
              );
            })}
          </ol>
        )}

        {(collapsedCount > 0 || isExpanded) && (
          <button
            type="button"
            onClick={() => toggleStdlib(thView.thread.key)}
            className="mt-2.5 inline-flex items-center gap-1.5 text-xs text-zinc-400 hover:text-zinc-100 transition-colors cursor-pointer"
          >
            {isExpanded ? (
              <>
                <ChevronDown className="w-3.5 h-3.5" />
                {t('collapseLibFrames')}
              </>
            ) : (
              <>
                <ChevronRight className="w-3.5 h-3.5" />
                {t('expandLibFrames', { n: collapsedCount })}
              </>
            )}
          </button>
        )}
      </div>
    );
  };

  return (
    <section className="surface-card rounded-xl overflow-hidden">
      {/* Toolbar Header */}
      <div className="px-5 py-3.5 border-b border-white/[0.06] flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-baseline gap-3">
          <h2 className="text-sm font-semibold text-zinc-100">
            {t('stackTitle')}
          </h2>
          {snap && (
            <span className="font-mono tabular-nums text-xs text-zinc-500">
              {t('topoSnapMeta', {
                idx: currentIndex + 1,
                total: payload.snapshots.length,
                sec: formatSec(snap.t),
              })}
            </span>
          )}
        </div>

        <div className="inline-flex items-center rounded-lg border border-white/[0.08] bg-[#09090B] p-0.5 shrink-0">
          <button
            type="button"
            onClick={() => setViewMode('split')}
            className={`px-2.5 py-1 rounded-md text-xs font-medium transition-colors whitespace-nowrap cursor-pointer ${
              viewMode === 'split'
                ? 'bg-zinc-800 text-zinc-100'
                : 'text-zinc-500 hover:text-zinc-200'
            }`}
          >
            {t('viewSplit')}
          </button>
          <button
            type="button"
            onClick={() => setViewMode('all')}
            className={`px-2.5 py-1 rounded-md text-xs font-medium transition-colors whitespace-nowrap cursor-pointer ${
              viewMode === 'all'
                ? 'bg-zinc-800 text-zinc-100'
                : 'text-zinc-500 hover:text-zinc-200'
            }`}
          >
            {t('viewAll')}
          </button>
        </div>
      </div>

      {/* Filter Row */}
      <div className="px-5 py-3 bg-[#0D0D10] border-b border-white/[0.06] flex flex-wrap items-center gap-3.5">
        <div className="relative flex-1 min-w-[240px]">
          <Search className="w-3.5 h-3.5 text-zinc-500 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
          <input
            type="search"
            value={searchQuery}
            onChange={(e) => onSearchChange(e.target.value)}
            aria-label={t('searchAria')}
            placeholder={t('searchPlaceholder')}
            className="w-full rounded-lg border border-white/[0.08] bg-[#09090B] pl-9 pr-3 py-1.5 text-xs text-zinc-100 placeholder:text-zinc-500 focus:outline-none focus:border-zinc-400 transition-colors"
          />
        </div>

        <label className="inline-flex items-center gap-2 text-xs text-zinc-300 cursor-pointer whitespace-nowrap shrink-0 select-none">
          <input
            type="checkbox"
            checked={activeOnly}
            onChange={(e) => onActiveOnlyChange(e.target.checked)}
            className="rounded border-zinc-700 bg-[#09090B] accent-zinc-100 cursor-pointer"
          />
          {t('chkActiveOnly')}
        </label>

        <label className="inline-flex items-center gap-2 text-xs text-zinc-300 cursor-pointer whitespace-nowrap shrink-0 select-none">
          <input
            type="checkbox"
            checked={businessOnly}
            onChange={(e) => onBusinessOnlyChange(e.target.checked)}
            className="rounded border-zinc-700 bg-[#09090B] accent-zinc-100 cursor-pointer"
          />
          {t('chkBusinessOnly')}
        </label>
      </div>

      {/* Body */}
      {filteredProcs.length === 0 ? (
        <div className="py-14 text-center text-xs text-zinc-500">
          {t('noMatchedThreads')}
        </div>
      ) : viewMode === 'split' && focusedPair ? (
        <div className="grid grid-cols-1 lg:grid-cols-12" data-testid="process-tree">
          {/* Left Process -> Thread Navigator */}
          <div className="lg:col-span-4 border-b lg:border-b-0 lg:border-r border-white/[0.06] bg-[#0C0C0F] divide-y divide-white/[0.06] max-h-[480px] overflow-y-auto">
            {filteredProcs.map((procView) => (
              <div key={procView.process.pid} className="p-3">
                <div className="flex items-center justify-between gap-2 px-2 pb-2 text-[11px] font-mono">
                  <div className="flex items-center gap-1.5 truncate">
                    <span className="text-zinc-400 font-semibold">[{procView.process.role}]</span>
                    <span className="text-zinc-100 font-semibold">PID {procView.process.pid}</span>
                    <span className="text-zinc-500 truncate">{procView.process.name}</span>
                  </div>
                  <span className="tabular-nums text-zinc-400 shrink-0">
                    {procView.cpuPct.toFixed(1)}% · {procView.rssMb.toFixed(0)}MB
                  </span>
                </div>

                <div className="space-y-1">
                  {procView.threads.map((thView) => {
                    const isFocused = focusedPair?.thread.thread.key === thView.thread.key;
                    const primaryFrame = pickPrimaryUserFrame(thView.frames);
                    const topFn = primaryFrame?.func;
                    return (
                      <button
                        key={thView.thread.key}
                        type="button"
                        onClick={() => onSelectThread(thView.thread.key)}
                        className={`w-full text-left rounded-lg px-2.5 py-2 transition-colors cursor-pointer ${
                          isFocused
                            ? 'bg-white/[0.08] text-zinc-50'
                            : 'hover:bg-white/[0.03] text-zinc-300'
                        }`}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="inline-flex items-center gap-2 font-mono text-xs font-medium truncate">
                            <span
                              className={`w-1.5 h-1.5 rounded-full shrink-0 ${stateSwatchColor(
                                thView.stateCode
                              )}`}
                              aria-hidden="true"
                            />
                            <span className="truncate">{thView.thread.name}</span>
                          </span>
                          <span className={`text-[11px] font-medium whitespace-nowrap shrink-0 ${stateTextColor(thView.stateCode)}`}>
                            {thView.stateLabel}
                          </span>
                        </div>
                        <div className="mt-1 pl-3.5 font-mono text-[11px] text-zinc-500 truncate">
                          {topFn ? `${topFn}()` : t('idleWait')}
                        </div>
                      </button>
                    );
                  })}
                </div>
              </div>
            ))}
          </div>

          {/* Right IDE Call Stack Trace Pane */}
          <div className="lg:col-span-8 p-5 bg-[#09090B]">
            <div className="flex flex-wrap items-start justify-between gap-4 pb-4 mb-4 border-b border-white/[0.06]">
              <div>
                <div className="flex flex-wrap items-center gap-2 font-mono">
                  <span className="text-sm font-semibold text-zinc-50">
                    {focusedPair.thread.thread.name}
                  </span>
                  <span className="text-xs text-zinc-500">
                    TID {focusedPair.thread.thread.tid}
                  </span>
                  <span aria-hidden="true" className="text-zinc-700">·</span>
                  <span className={`font-sans text-xs font-semibold ${stateTextColor(focusedPair.thread.stateCode)}`}>
                    {focusedPair.thread.stateLabel}
                  </span>
                </div>
                <p className="mt-1 font-mono text-[11px] text-zinc-500 break-all">
                  [{focusedPair.proc.process.role}] PID {focusedPair.proc.process.pid} — {focusedPair.proc.process.cmdline}
                </p>
              </div>

              <div className="flex flex-wrap items-center gap-x-4 gap-y-1 font-mono tabular-nums text-xs text-zinc-400">
                <span>CPU <strong className="text-zinc-200">{focusedPair.proc.cpuPct.toFixed(1)}%</strong></span>
                <span>RSS <strong className="text-zinc-200">{focusedPair.proc.rssMb.toFixed(1)} MB</strong></span>
                <span>FD <strong className="text-zinc-200">{focusedPair.proc.openFds}</strong></span>
                <span>TCP <strong className="text-zinc-200">{focusedPair.proc.tcpConns}</strong></span>
              </div>
            </div>

            {renderStackList(focusedPair.thread)}
          </div>
        </div>
      ) : (
        <div className="p-5 space-y-4 bg-[#09090B]" data-testid="process-tree">
          {filteredProcs.map((procView) => (
            <div
              key={procView.process.pid}
              className="rounded-lg border border-white/[0.07] bg-[#0D0D10] overflow-hidden"
            >
              <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-2.5 bg-[#141418] border-b border-white/[0.06]">
                <div className="flex items-center gap-2 font-mono text-xs">
                  <span className="font-semibold text-zinc-400">[{procView.process.role}]</span>
                  <span className="font-semibold text-zinc-100">PID {procView.process.pid}</span>
                  <span aria-hidden="true" className="text-zinc-700">·</span>
                  <span className="text-zinc-300">{procView.process.name}</span>
                </div>
                <div className="flex flex-wrap items-center gap-x-4 gap-y-1 font-mono tabular-nums text-xs text-zinc-400">
                  <span>CPU {procView.cpuPct.toFixed(1)}%</span>
                  <span>RSS {procView.rssMb.toFixed(1)} MB</span>
                  <span>{t('threadsCount', { n: procView.numThreads })}</span>
                  <span>FD {procView.openFds}</span>
                  <span>TCP {procView.tcpConns}</span>
                </div>
              </div>
              <div className="divide-y divide-white/[0.06]">
                {procView.threads.map((thView) => (
                  <div key={thView.thread.key} className="p-4">
                    <div className="flex items-center justify-between gap-2 mb-2.5">
                      <span className="font-mono text-xs font-semibold text-zinc-100">
                        {thView.thread.name}{' '}
                        <span className="font-normal text-zinc-500">TID {thView.thread.tid}</span>
                      </span>
                      <span className={`text-xs font-semibold ${stateTextColor(thView.stateCode)}`}>
                        {thView.stateLabel}
                      </span>
                    </div>
                    {renderStackList(thView)}
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
