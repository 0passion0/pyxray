import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  ArrowUpRight,
  Crosshair,
  Maximize2,
  Minimize2,
  Minus,
  Plus,
  Scan,
} from 'lucide-react';
import type { PyXrayReportPayload } from '../types/pyxray';
import { useI18n } from '../utils/I18nContext';
import { tSubTag } from '../utils/i18n';
import {
  buildTopologyModel,
  type TopologyProcessNode,
  type TopologyThreadNode,
} from '../utils/topologyLayout';
import {
  clampScale,
  computeFitTransform,
  computeFocusTransform,
  computeMinimapViewportRect,
  minimapPointToTransform,
  type ViewportTransform,
  zoomAtPoint,
} from '../utils/topologyViewport';

interface RuntimeTopologyGraphProps {
  payload: PyXrayReportPayload;
  currentIndex: number;
  selectedThreadKey: string | null;
  onSelectThread: (threadKey: string,frameId?:number) => void;
  onOpenMemory?: () => void;
}

type TopologyFilterMode = 'all' | 'active' | 'alerts';

interface HoverPreview {
  kind: 'process' | 'thread' | 'frame';
  title: string;
  subtitle: string;
  detail: string;
  accent: string;
}

function stateStroke(state: number): string {
  if (state === 5 || state === 4 || state === 2) return '#F43F5E';
  if (state === 1) return '#F59E0B';
  if (state === 0) return '#10B981';
  return '#52525B';
}

function stateTextColor(state: number): string {
  if (state === 5 || state === 4 || state === 2) return '#FB7185';
  if (state === 1) return '#FBBF24';
  if (state === 0) return '#34D399';
  return '#8A8A94';
}

function catColor(cat: number): string {
  if (cat === 0) return '#10B981';
  if (cat === 1) return '#60A5FA';
  if (cat === 2 || cat === 3) return '#F59E0B';
  if (cat === 4) return '#F43F5E';
  return '#71717A';
}

function procSeverityAccent(sev: TopologyProcessNode['severity']): string {
  if (sev === 'critical') return '#F43F5E';
  if (sev === 'warning') return '#F59E0B';
  if (sev === 'active') return '#10B981';
  return '#52525B';
}

function clip(text: string, maxLen: number): string {
  if (text.length <= maxLen) return text;
  return `${text.slice(0, Math.max(1, maxLen - 1))}…`;
}

const MINIMAP_W = 188;
const MINIMAP_H = 104;

export function RuntimeTopologyGraph({
  payload,
  currentIndex,
  selectedThreadKey,
  onSelectThread,
  onOpenMemory,
}: RuntimeTopologyGraphProps) {
  const { lang, t } = useI18n();
  const [selectedPid, setSelectedPid] = useState<number | null>(null);
  const [showIdleThreads, setShowIdleThreads] = useState<boolean>(true);
  const [compactChains, setCompactChains] = useState<boolean>(false);
  const [showSystemLibs, setShowSystemLibs] = useState<boolean>(false);
  const [filterMode, setFilterMode] = useState<TopologyFilterMode>('all');
  const [isFullscreen, setIsFullscreen] = useState<boolean>(false);
  const [hoverPreview, setHoverPreview] = useState<HoverPreview | null>(null);

  // Pan & Zoom camera transform state
  const viewportRef = useRef<HTMLDivElement | null>(null);
  const [viewportSize, setViewportSize] = useState<{ w: number; h: number }>({ w: 0, h: 0 });
  const [transform, setTransform] = useState<ViewportTransform>({ x: 0, y: 0, scale: 1 });
  const [isPanning, setIsPanning] = useState<boolean>(false);
  const panStateRef = useRef<{
    active: boolean;
    startX: number;
    startY: number;
    originX: number;
    originY: number;
    moved: boolean;
  }>({ active: false, startX: 0, startY: 0, originX: 0, originY: 0, moved: false });
  const minimapDragRef = useRef<boolean>(false);
  const hasAutoFittedKeyRef = useRef<string>('');

  const model = useMemo(
    () => buildTopologyModel(payload, currentIndex, lang, showSystemLibs),
    [payload, currentIndex, lang, showSystemLibs]
  );

  // Filter processes & threads cleanly for high-density topologies
  const filteredProcesses = useMemo(() => {
    return model.processes.filter((proc) => {
      if (filterMode === 'alerts') {
        return proc.severity === 'critical' || proc.severity === 'warning';
      }
      if (filterMode === 'active') {
        return proc.severity !== 'idle' || proc.pid === selectedPid;
      }
      return true;
    });
  }, [model.processes, filterMode, selectedPid]);

  // Compute architectural SVG topology layout with process swim-group enclosures
  const layout = useMemo(() => {
    const PROC_W = 264;
    const PROC_H = 126;
    const THREAD_W = 224;
    const THREAD_H = 82;
    const THREAD_GAP = 34;
    const ENCLOSURE_PAD_X = 28;
    const ENCLOSURE_PAD_TOP = 24;
    const ENCLOSURE_PAD_BOTTOM = 24;
    const PROC_GAP = 64;
    const FRAME_W = 204;
    const FRAME_H = 46;
    const FRAME_GAP = 14;
    const PAD_X = 48;
    const PROC_Y = 56;
    const THREAD_Y = PROC_Y + PROC_H + 58;
    const FRAME_START_Y = THREAD_Y + THREAD_H + 34;

    interface PlacedFrame {
      x: number;
      y: number;
      w: number;
      h: number;
      step: TopologyThreadNode['chain'][number];
    }

    interface PlacedThread {
      x: number;
      y: number;
      w: number;
      h: number;
      cx: number;
      thread: TopologyThreadNode;
      frames: PlacedFrame[];
      hiddenFrameCount: number;
      bottomY: number;
    }

    interface PlacedProcess {
      x: number;
      y: number;
      w: number;
      h: number;
      cx: number;
      boxX: number;
      boxY: number;
      boxW: number;
      boxH: number;
      proc: TopologyProcessNode;
      threads: PlacedThread[];
    }

    const placedProcs: PlacedProcess[] = [];
    let cursorX = PAD_X;
    let maxBottom = THREAD_Y + THREAD_H + 72;
    let totalVisibleThreads = 0;

    for (const proc of filteredProcesses) {
      const visibleThreads = showIdleThreads
        ? proc.threads
        : proc.threads.filter((th) => th.state !== 3 || th.key === selectedThreadKey);
      const list = visibleThreads.length > 0 ? visibleThreads : proc.threads.slice(0, 1);
      totalVisibleThreads += list.length;

      const threadsTotalW = list.length * THREAD_W + Math.max(0, list.length - 1) * THREAD_GAP;
      const innerW = Math.max(PROC_W, threadsTotalW);
      const boxW = innerW + ENCLOSURE_PAD_X * 2;
      const boxX = cursorX;
      const procX = boxX + (boxW - PROC_W) / 2;
      const procCx = procX + PROC_W / 2;

      let tx = boxX + (boxW - threadsTotalW) / 2;
      let groupMaxBottom = THREAD_Y + THREAD_H + 14;

      const placedThreads: PlacedThread[] = [];
      for (const th of list) {
        const tCx = tx + THREAD_W / 2;
        const frames: PlacedFrame[] = [];
        let fy = FRAME_START_Y;
        const maxChain = th.state === 3 ? 1 : compactChains ? 2 : (showSystemLibs ? 6 : 4);
        const chainToRender = th.chain.slice(-maxChain);
        for (const step of chainToRender) {
          frames.push({
            x: tCx - FRAME_W / 2,
            y: fy,
            w: FRAME_W,
            h: FRAME_H,
            step,
          });
          fy += FRAME_H + FRAME_GAP;
        }
        const hiddenFrameCount = Math.max(0, th.totalFrames - frames.length);
        const threadBottom =
          frames.length > 0
            ? frames[frames.length - 1].y + FRAME_H + (hiddenFrameCount > 0 ? 24 : 8)
            : THREAD_Y + THREAD_H + 10;

        groupMaxBottom = Math.max(groupMaxBottom, threadBottom);

        placedThreads.push({
          x: tx,
          y: THREAD_Y,
          w: THREAD_W,
          h: THREAD_H,
          cx: tCx,
          thread: th,
          frames,
          hiddenFrameCount,
          bottomY: threadBottom,
        });
        tx += THREAD_W + THREAD_GAP;
      }

      const boxY = PROC_Y - ENCLOSURE_PAD_TOP;
      const boxH = groupMaxBottom - boxY + ENCLOSURE_PAD_BOTTOM;
      maxBottom = Math.max(maxBottom, boxY + boxH + 40);

      placedProcs.push({
        x: procX,
        y: PROC_Y,
        w: PROC_W,
        h: PROC_H,
        cx: procCx,
        boxX,
        boxY,
        boxW,
        boxH,
        proc,
        threads: placedThreads,
      });

      cursorX += boxW + PROC_GAP;
    }

    const totalW = Math.max(980, placedProcs.length > 0 ? cursorX - PROC_GAP + PAD_X : 980);
    const totalH = Math.max(420, maxBottom);
    return {
      placedProcs,
      totalW,
      totalH,
      totalVisibleThreads,
      PROC_Y,
      PROC_H,
    };
  }, [filteredProcesses, showIdleThreads, compactChains, showSystemLibs, selectedThreadKey]);

  // Determine focused thread / process for live readout bar & Focus button
  const focusedInfo = useMemo(() => {
    for (const p of model.processes) {
      for (const th of p.threads) {
        if (th.key === selectedThreadKey) return { proc: p, thread: th };
      }
    }
    if (selectedPid !== null) {
      const p = model.processes.find((x) => x.pid === selectedPid);
      if (p) return { proc: p, thread: p.threads[0] ?? null };
    }
    const firstActive = model.processes
      .flatMap((p) => p.threads.map((th) => ({ proc: p, thread: th })))
      .find((x) => x.thread.state === 5 || x.thread.state === 4 || x.thread.state === 2)
      ?? model.processes
        .flatMap((p) => p.threads.map((th) => ({ proc: p, thread: th })))
        .find((x) => x.thread.state !== 3);
    if (firstActive) return firstActive;
    const fp = model.processes[0];
    return fp ? { proc: fp, thread: fp.threads[0] ?? null } : null;
  }, [model, selectedThreadKey, selectedPid]);

  // Measure viewport dimensions accurately via ResizeObserver
  useEffect(() => {
    const el = viewportRef.current;
    if (!el) return;
    const updateSize = () => {
      const rect = el.getBoundingClientRect();
      if (rect.width > 0 && rect.height > 0) {
        setViewportSize({ w: rect.width, h: rect.height });
      }
    };
    updateSize();
    const ro = new ResizeObserver(updateSize);
    ro.observe(el);
    return () => ro.disconnect();
  }, [isFullscreen]);

  const handleFitView = useCallback(() => {
    setTransform(
      computeFitTransform(layout.totalW, layout.totalH, viewportSize.w, viewportSize.h, 32, 1.05)
    );
  }, [layout.totalW, layout.totalH, viewportSize.w, viewportSize.h]);

  const handleResetScale = useCallback(() => {
    const cx = viewportSize.w / 2;
    const cy = viewportSize.h / 2;
    setTransform((prev) => zoomAtPoint(prev, 1, cx, cy));
  }, [viewportSize.w, viewportSize.h]);

  const handleZoomBy = useCallback(
    (factor: number) => {
      const cx = viewportSize.w / 2;
      const cy = viewportSize.h / 2;
      setTransform((prev) => zoomAtPoint(prev, prev.scale * factor, cx, cy));
    },
    [viewportSize.w, viewportSize.h]
  );

  const handleFocusNode = useCallback(
    (targetPid?: number, targetThreadKey?: string) => {
      const pid = targetPid ?? focusedInfo?.proc.pid ?? null;
      const tk = targetThreadKey ?? focusedInfo?.thread?.key ?? null;
      for (const pp of layout.placedProcs) {
        if (tk) {
          const pt = pp.threads.find((x) => x.thread.key === tk);
          if (pt) {
            const rect = {
              x: Math.min(pp.x, pt.x) - 24,
              y: pp.y - 12,
              w: Math.max(pp.x + pp.w, pt.x + pt.w) - Math.min(pp.x, pt.x) + 48,
              h: pt.bottomY - pp.y + 32,
            };
            setTransform(computeFocusTransform(rect, viewportSize.w, viewportSize.h, 1.05));
            return;
          }
        }
        if (pid !== null && pp.proc.pid === pid) {
          setTransform(
            computeFocusTransform(
              { x: pp.boxX, y: pp.boxY, w: pp.boxW, h: pp.boxH },
              viewportSize.w,
              viewportSize.h,
              1.0
            )
          );
          return;
        }
      }
      handleFitView();
    },
    [focusedInfo, layout.placedProcs, viewportSize.w, viewportSize.h, handleFitView]
  );

  // Auto-fit when report, filter, compact mode, idle toggle, or fullscreen changes
  // (intentionally NOT on currentIndex changes so users stay zoomed on their target while replaying!)
  useEffect(() => {
    const key = `${payload.meta.serviceName}|${payload.processes.length}|${filterMode}|${showIdleThreads}|${compactChains}|${showSystemLibs}|${isFullscreen}|${viewportSize.w}|${viewportSize.h}`;
    if (viewportSize.w <= 0 || viewportSize.h <= 0) return;
    if (hasAutoFittedKeyRef.current !== key) {
      hasAutoFittedKeyRef.current = key;
      setTransform(
        computeFitTransform(layout.totalW, layout.totalH, viewportSize.w, viewportSize.h, 32, 1.05)
      );
    }
  }, [
    payload.meta.serviceName,
    payload.processes.length,
    filterMode,
    showIdleThreads,
    compactChains,
    showSystemLibs,
    isFullscreen,
    layout.totalW,
    layout.totalH,
    viewportSize.w,
    viewportSize.h,
  ]);

  // Wheel zoom anchored at cursor (non-passive so scrolling wheel zooms cleanly without fighting page scroll)
  useEffect(() => {
    const el = viewportRef.current;
    if (!el) return;
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      const rect = el.getBoundingClientRect();
      const cursorX = e.clientX - rect.left;
      const cursorY = e.clientY - rect.top;
      const zoomFactor = e.deltaY < 0 ? 1.14 : 1 / 1.14;
      setTransform((prev) => zoomAtPoint(prev, prev.scale * zoomFactor, cursorX, cursorY));
    };
    el.addEventListener('wheel', onWheel, { passive: false });
    return () => el.removeEventListener('wheel', onWheel);
  }, [isFullscreen]);

  // Escape key exits fullscreen; +/-/0/f work when fullscreen
  useEffect(() => {
    if (!isFullscreen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setIsFullscreen(false);
      } else if (e.key === '+' || e.key === '=') {
        e.preventDefault();
        handleZoomBy(1.2);
      } else if (e.key === '-') {
        e.preventDefault();
        handleZoomBy(1 / 1.2);
      } else if (e.key === '0') {
        e.preventDefault();
        handleFitView();
      } else if (e.key.toLowerCase() === 'f') {
        e.preventDefault();
        handleFocusNode();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [isFullscreen, handleZoomBy, handleFitView, handleFocusNode]);

  // Pointer drag-to-pan handlers
  const handlePointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
    if (e.button !== 0) return;
    const target = e.target as HTMLElement;
    if (target.closest('[data-topo-hud="true"]')) return;
    panStateRef.current = {
      active: true,
      startX: e.clientX,
      startY: e.clientY,
      originX: transform.x,
      originY: transform.y,
      moved: false,
    };
    setIsPanning(true);
    e.currentTarget.setPointerCapture(e.pointerId);
  };

  const handlePointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
    if (!panStateRef.current.active) return;
    const dx = e.clientX - panStateRef.current.startX;
    const dy = e.clientY - panStateRef.current.startY;
    if (Math.abs(dx) > 4 || Math.abs(dy) > 4) {
      panStateRef.current.moved = true;
    }
    setTransform((prev) => ({
      ...prev,
      x: panStateRef.current.originX + dx,
      y: panStateRef.current.originY + dy,
    }));
  };

  const handlePointerUp = (e: React.PointerEvent<HTMLDivElement>) => {
    if (!panStateRef.current.active) return;
    panStateRef.current.active = false;
    setIsPanning(false);
    if (e.currentTarget.hasPointerCapture(e.pointerId)) {
      e.currentTarget.releasePointerCapture(e.pointerId);
    }
  };

  const handleCanvasDoubleClick = (e: React.MouseEvent<HTMLDivElement>) => {
    const target = e.target as HTMLElement;
    if (target.closest('[data-topo-hud="true"]') || target.closest('[data-topo-node="true"]')) return;
    const el = viewportRef.current;
    if (!el) return;
    const rect = el.getBoundingClientRect();
    setTransform((prev) =>
      zoomAtPoint(prev, clampScale(prev.scale * 1.35), e.clientX - rect.left, e.clientY - rect.top)
    );
  };

  // Minimap click & drag navigation
  const panFromMinimapEvent = (e: React.PointerEvent<SVGSVGElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const mx = e.clientX - rect.left;
    const my = e.clientY - rect.top;
    setTransform((prev) =>
      minimapPointToTransform(
        mx,
        my,
        MINIMAP_W,
        MINIMAP_H,
        layout.totalW,
        layout.totalH,
        viewportSize.w,
        viewportSize.h,
        prev.scale
      )
    );
  };

  const minimapViewportRect = useMemo(
    () =>
      computeMinimapViewportRect(
        transform,
        layout.totalW,
        layout.totalH,
        viewportSize.w,
        viewportSize.h,
        MINIMAP_W,
        MINIMAP_H
      ),
    [transform, layout.totalW, layout.totalH, viewportSize.w, viewportSize.h]
  );

  const minimapScale = Math.min(MINIMAP_W / layout.totalW, MINIMAP_H / layout.totalH);
  const minimapOffX = (MINIMAP_W - layout.totalW * minimapScale) / 2;
  const minimapOffY = (MINIMAP_H - layout.totalH * minimapScale) / 2;
  const zoomPct = Math.round(transform.scale * 100);
  const gridStep = Math.max(14, Math.min(48, 24 * transform.scale));

  const wrapperClass = isFullscreen
    ? 'fixed inset-0 z-50 bg-[#09090B] flex flex-col overflow-hidden'
    : 'surface-card rounded-xl overflow-hidden';

  return (
    <section
      className={wrapperClass}
      data-testid="topology-section"
      data-fullscreen={isFullscreen ? 'true' : 'false'}
    >
      {/* Top Header Row */}
      <div className="px-5 py-3 border-b border-white/[0.06] flex flex-wrap items-center justify-between gap-3 bg-[#111114]">
        <div className="flex flex-wrap items-baseline gap-2.5 min-w-0">
          <h2 className="text-sm font-semibold text-zinc-100 whitespace-nowrap">
            {t('topoTitle')}
          </h2>
          <span className="font-mono text-xs text-zinc-500 whitespace-nowrap">
            {t('topoSnapMeta', {
              idx: currentIndex + 1,
              total: payload.snapshots.length,
              sec: `${(model.elapsedMs / 1000).toFixed(1)}s`,
            })}
            {' · '}
            {t('topoVisibleCount', {
              procs: layout.placedProcs.length,
              threads: layout.totalVisibleThreads,
            })}
          </span>
        </div>

        {/* Process Filter & Quick Jump Controls */}
        <div className="flex flex-wrap items-center gap-2.5 text-xs">
          <div
            className="inline-flex items-center rounded-lg border border-white/[0.08] bg-[#0B0B0E] p-0.5"
            role="group"
            aria-label={t('topoFilterAll')}
          >
            {(['all', 'active', 'alerts'] as const).map((mode) => {
              const labelKey =
                mode === 'all'
                  ? 'topoFilterAll'
                  : mode === 'active'
                    ? 'topoFilterActive'
                    : 'topoFilterAlerts';
              const active = filterMode === mode;
              return (
                <button
                  key={mode}
                  type="button"
                  onClick={() => setFilterMode(mode)}
                  className={`px-2.5 py-1 rounded-md text-[11.5px] font-medium transition-colors whitespace-nowrap cursor-pointer ${
                    active
                      ? 'bg-zinc-800 text-zinc-50'
                      : 'text-zinc-400 hover:text-zinc-200'
                  }`}
                >
                  {t(labelKey)}
                </button>
              );
            })}
          </div>

          <select
            aria-label={t('topoAllProcsJump')}
            value=""
            onChange={(e) => {
              const pid = Number(e.target.value);
              if (!Number.isFinite(pid) || pid <= 0) return;
              setFilterMode('all');
              setSelectedPid(pid);
              const proc = model.processes.find((p) => p.pid === pid);
              if (proc?.threads[0]) {
                onSelectThread(proc.threads[0].key);
              }
              window.requestAnimationFrame(() => handleFocusNode(pid));
            }}
            className="rounded-lg border border-white/[0.09] bg-[#0B0B0E] text-zinc-300 px-2.5 py-1.5 text-[11.5px] font-mono focus:outline-none focus:border-white/25 cursor-pointer"
          >
            <option value="">{t('topoAllProcsJump')}</option>
            {model.processes.map((p, idx) => (
              <option key={p.pid} value={p.pid}>
                {p.role === 'Master' ? 'M' : `P${idx}`} · [{p.role}] PID {p.pid} ({p.cpuPct?.toFixed(0) ?? '—'}% CPU · {p.pssMb?.toFixed(0) ?? '—'}M)
              </option>
            ))}
          </select>

          <button
            type="button"
            onClick={() => setIsFullscreen((v) => !v)}
            aria-label={isFullscreen ? t('topoFullscreenExit') : t('topoFullscreenEnter')}
            className="inline-flex items-center gap-1.5 rounded-lg border border-white/[0.09] bg-[#18181B] hover:bg-zinc-800 text-zinc-200 px-2.5 py-1.5 text-[11.5px] font-medium transition-colors whitespace-nowrap cursor-pointer"
          >
            {isFullscreen ? (
              <>
                <Minimize2 className="w-3.5 h-3.5 text-zinc-400" />
                {t('topoFullscreenExit')}
              </>
            ) : (
              <>
                <Maximize2 className="w-3.5 h-3.5 text-zinc-400" />
                {t('topoFullscreenEnter')}
              </>
            )}
          </button>
        </div>
      </div>

      {/* Slim Secondary Strip: Semantic Legend + Display Toggles */}
      <div className="px-5 py-2 border-b border-white/[0.05] bg-[#0D0D10] flex flex-wrap items-center justify-between gap-3 text-[11.5px]">
        <div className="flex flex-wrap items-center gap-4 text-zinc-400">
          <span className="inline-flex items-center gap-1.5 whitespace-nowrap">
            <span className="w-2 h-2 rounded-full bg-emerald-500 inline-block" />
            {t('topoLegendBiz')}
          </span>
          <span className="inline-flex items-center gap-1.5 whitespace-nowrap">
            <span className="w-2 h-2 rounded-full bg-amber-500 inline-block" />
            {t('topoLegendIo')}
          </span>
          <span className="inline-flex items-center gap-1.5 whitespace-nowrap">
            <span className="w-2 h-2 rounded-full bg-rose-500 inline-block" />
            {t('topoLegendBlock')}
          </span>
          <span className="inline-flex items-center gap-1.5 whitespace-nowrap">
            <span className="w-2 h-2 rounded-full bg-zinc-500 inline-block" />
            {t('topoLegendIdle')}
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-4 text-zinc-400">
          <label className="inline-flex items-center gap-1.5 hover:text-zinc-200 cursor-pointer select-none whitespace-nowrap">
            <input
              type="checkbox"
              checked={showIdleThreads}
              onChange={(e) => setShowIdleThreads(e.target.checked)}
              className="rounded border-zinc-700 bg-zinc-900 accent-zinc-100"
            />
            {t('topoShowIdle')}
          </label>
          <label className="inline-flex items-center gap-1.5 hover:text-zinc-200 cursor-pointer select-none whitespace-nowrap">
            <input
              type="checkbox"
              checked={compactChains}
              onChange={(e) => setCompactChains(e.target.checked)}
              className="rounded border-zinc-700 bg-zinc-900 accent-zinc-100"
            />
            {t('topoCompactChains')}
          </label>
          <label className="inline-flex items-center gap-1.5 hover:text-zinc-200 cursor-pointer select-none whitespace-nowrap">
            <input
              type="checkbox"
              checked={showSystemLibs}
              onChange={(e) => setShowSystemLibs(e.target.checked)}
              className="rounded border-zinc-700 bg-zinc-900 accent-zinc-100"
            />
            {t('topoShowSystemLibs')}
          </label>
        </div>
      </div>

      {/* Main Interactive Infinite Pan & Zoom Canvas */}
      <div
        ref={viewportRef}
        data-testid="topology-viewport"
        data-zoom={zoomPct}
        data-pan-x={Math.round(transform.x)}
        data-pan-y={Math.round(transform.y)}
        onPointerDown={handlePointerDown}
        onPointerMove={handlePointerMove}
        onPointerUp={handlePointerUp}
        onPointerCancel={handlePointerUp}
        onDoubleClick={handleCanvasDoubleClick}
        className={`relative overflow-hidden select-none bg-[#07070A] ${
          isFullscreen ? 'flex-1 min-h-0' : 'h-[560px]'
        } ${isPanning ? 'cursor-grabbing' : 'cursor-grab'}`}
        style={{
          touchAction: 'none',
          backgroundImage:
            'radial-gradient(circle at 1px 1px, rgba(255,255,255,0.065) 1px, transparent 0)',
          backgroundSize: `${gridStep}px ${gridStep}px`,
          backgroundPosition: `${transform.x % gridStep}px ${transform.y % gridStep}px`,
        }}
      >
        {/* Subtle ambient top depth gradient */}
        <div
          className="pointer-events-none absolute inset-0"
          style={{
            background:
              'radial-gradient(ellipse 70% 45% at 50% 0%, rgba(255,255,255,0.028), transparent 70%)',
          }}
        />

        {layout.placedProcs.length === 0 ? (
          <div className="absolute inset-0 flex flex-col items-center justify-center gap-3 text-center px-6">
            <p className="text-sm text-zinc-400">{t('topoEmptyFiltered')}</p>
            <button
              type="button"
              onClick={() => setFilterMode('all')}
              className="rounded-lg border border-white/15 bg-zinc-900 hover:bg-zinc-800 px-3.5 py-1.5 text-xs font-medium text-zinc-100 cursor-pointer"
            >
              {t('topoFilterAll')}
            </button>
          </div>
        ) : (
          <svg
            width="100%"
            height="100%"
            className="block w-full h-full"
            role="img"
            aria-label={t('topoAria')}
          >
            <defs>
              <linearGradient id="procCardBg" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#16161B" />
                <stop offset="100%" stopColor="#101014" />
              </linearGradient>
              <linearGradient id="threadCardBg" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#141419" />
                <stop offset="100%" stopColor="#0E0E12" />
              </linearGradient>
              <marker
                id="arrowMuted"
                viewBox="0 0 10 10"
                refX="8"
                refY="5"
                markerWidth="6"
                markerHeight="6"
                orient="auto-start-reverse"
              >
                <path d="M 0 1.5 L 8.5 5 L 0 8.5 z" fill="#52525B" />
              </marker>
              <marker
                id="arrowBiz"
                viewBox="0 0 10 10"
                refX="8"
                refY="5"
                markerWidth="6"
                markerHeight="6"
                orient="auto-start-reverse"
              >
                <path d="M 0 1.5 L 8.5 5 L 0 8.5 z" fill="#10B981" />
              </marker>
              <marker
                id="arrowWarn"
                viewBox="0 0 10 10"
                refX="8"
                refY="5"
                markerWidth="6"
                markerHeight="6"
                orient="auto-start-reverse"
              >
                <path d="M 0 1.5 L 8.5 5 L 0 8.5 z" fill="#F59E0B" />
              </marker>
              <marker
                id="arrowCrit"
                viewBox="0 0 10 10"
                refX="8"
                refY="5"
                markerWidth="6"
                markerHeight="6"
                orient="auto-start-reverse"
              >
                <path d="M 0 1.5 L 8.5 5 L 0 8.5 z" fill="#F43F5E" />
              </marker>
            </defs>

            {/* World Camera Layer: Pure Vector Transform (Razor-Sharp at Every Zoom Level) */}
            <g transform={`translate(${transform.x}, ${transform.y}) scale(${transform.scale})`}>
              {/* 0. Subtle Architectural Process Swim-Group Enclosures */}
              {layout.placedProcs.map((pp, pIdx) => {
                const p = pp.proc;
                const accent = procSeverityAccent(p.severity);
                const isSelectedProc = selectedPid === p.pid || focusedInfo?.proc.pid === p.pid;
                const labelTag = p.role === 'Master' ? 'M' : `P${pIdx}`;
                return (
                  <g key={`enclosure-${p.pid}`}>
                    <rect
                      x={pp.boxX}
                      y={pp.boxY}
                      width={pp.boxW}
                      height={pp.boxH}
                      rx={18}
                      fill={
                        p.severity === 'critical'
                          ? 'rgba(244,63,94,0.028)'
                          : isSelectedProc
                            ? 'rgba(255,255,255,0.024)'
                            : 'rgba(255,255,255,0.014)'
                      }
                      stroke={p.severity === 'critical' ? accent : '#FFFFFF'}
                      strokeOpacity={
                        p.severity === 'critical' ? 0.24 : isSelectedProc ? 0.14 : 0.065
                      }
                      strokeWidth={1}
                    />
                    <text
                      x={pp.boxX + 16}
                      y={pp.boxY + 17}
                      fill="#52525B"
                      fontSize={10}
                      fontWeight={600}
                      fontFamily="JetBrains Mono, monospace"
                    >
                      {labelTag} · {p.role} · {pp.threads.length}/{p.threads.length}T
                    </text>
                  </g>
                );
              })}

              {/* 1. Horizontal Concurrency Bus Connectors between Process Nodes */}
              {layout.placedProcs.map((pp, idx) => {
                if (idx === layout.placedProcs.length - 1) return null;
                const next = layout.placedProcs[idx + 1];
                const x1 = pp.x + pp.w;
                const x2 = next.x;
                const y = pp.y + pp.h / 2;
                const midX = (x1 + x2) / 2;
                const label = pp.proc.role === 'Master' ? t('topoMasterConn') : t('topoWorkerConn');
                const badgeW = Math.max(76, label.length * 6.8 + 20);
                return (
                  <g key={`conc-${pp.proc.pid}-${next.proc.pid}`}>
                    <line
                      x1={x1 + 4}
                      y1={y}
                      x2={x2 - 4}
                      y2={y}
                      stroke="rgba(255,255,255,0.2)"
                      strokeWidth={1.5}
                      strokeDasharray={pp.proc.role === 'Master' ? '5 4' : undefined}
                    />
                    <circle cx={x1 + 2} cy={y} r={3} fill="#27272A" stroke="rgba(255,255,255,0.3)" strokeWidth={1} />
                    <circle cx={x2 - 2} cy={y} r={3} fill="#27272A" stroke="rgba(255,255,255,0.3)" strokeWidth={1} />
                    <rect
                      x={midX - badgeW / 2}
                      y={y - 12}
                      width={badgeW}
                      height={24}
                      rx={6}
                      fill="#111115"
                      stroke="rgba(255,255,255,0.12)"
                    />
                    <text
                      x={midX}
                      y={y + 4}
                      textAnchor="middle"
                      fill="#D4D4D8"
                      fontSize={10.5}
                      fontWeight={600}
                    >
                      {label}
                    </text>
                  </g>
                );
              })}

              {/* 2. Process -> Thread Branching Arrows & Thread -> Stack Vertical Chains */}
              {layout.placedProcs.map((pp) =>
                pp.threads.map((pt) => {
                  const stroke = stateStroke(pt.thread.state);
                  const isSel = selectedThreadKey === pt.thread.key;
                  const marker =
                    pt.thread.state === 5 || pt.thread.state === 4 || pt.thread.state === 2
                      ? 'url(#arrowCrit)'
                      : pt.thread.state === 1
                        ? 'url(#arrowWarn)'
                        : pt.thread.state === 0
                          ? 'url(#arrowBiz)'
                          : 'url(#arrowMuted)';
                  const startX = pp.cx;
                  const startY = pp.y + pp.h;
                  const endX = pt.cx;
                  const endY = pt.y - 3;
                  const midY = startY + (endY - startY) * 0.52;

                  return (
                    <g key={`edges-${pt.thread.key}`}>
                      <circle cx={startX} cy={startY} r={3} fill="#18181B" stroke={stroke} strokeWidth={1.1} />
                      <path
                        d={`M ${startX} ${startY} C ${startX} ${midY}, ${endX} ${midY}, ${endX} ${endY}`}
                        fill="none"
                        stroke={stroke}
                        strokeWidth={isSel ? 2.2 : pt.thread.state === 3 ? 1.15 : 1.7}
                        strokeOpacity={isSel ? 0.98 : pt.thread.state === 3 ? 0.4 : 0.8}
                        markerEnd={marker}
                      />

                      {/* Clean Self-loop arc (↻) inside dedicated thread gap */}
                      {pt.thread.isLooping && (
                        <path
                          d={`M ${pt.x} ${pt.y + 22} C ${pt.x - 22} ${pt.y + 12}, ${pt.x - 22} ${pt.y + 68}, ${pt.x - 2} ${pt.y + 58}`}
                          fill="none"
                          stroke={stroke}
                          strokeWidth={1.35}
                          strokeOpacity={pt.thread.state === 3 ? 0.5 : 0.88}
                          strokeDasharray={pt.thread.state === 3 ? '3 3' : undefined}
                          markerEnd={marker}
                        />
                      )}

                      {/* Vertical call chain connectors from Thread down through Stack Frames */}
                      {pt.frames.map((pf, fIdx) => {
                        const fromY =
                          fIdx === 0 ? pt.y + pt.h : pt.frames[fIdx - 1].y + pt.frames[fIdx - 1].h;
                        const toY = pf.y - 3;
                        const fCol = catColor(pf.step.frame.category);
                        return (
                          <line
                            key={`edge-${pt.thread.key}-${fIdx}`}
                            x1={pt.cx}
                            y1={fromY}
                            x2={pt.cx}
                            y2={toY}
                            stroke={fCol}
                            strokeOpacity={isSel ? 0.9 : 0.62}
                            strokeWidth={isSel ? 1.7 : 1.35}
                            markerEnd={
                              pf.step.frame.category === 4
                                ? 'url(#arrowCrit)'
                                : pf.step.frame.category === 2 || pf.step.frame.category === 3
                                  ? 'url(#arrowWarn)'
                                  : pf.step.frame.category === 0
                                    ? 'url(#arrowBiz)'
                                    : 'url(#arrowMuted)'
                            }
                          />
                        );
                      })}
                    </g>
                  );
                })
              )}

              {/* 3. Process Nodes (Top Layer: M, P1, P2, ...) */}
              {layout.placedProcs.map((pp, pIdx) => {
                const p = pp.proc;
                const accent = procSeverityAccent(p.severity);
                const isSelected = selectedPid === p.pid || focusedInfo?.proc.pid === p.pid;
                const cpuBarW = Math.min(100, Math.max(0, p.cpuPct ?? 0));
                const memRatio = p.rssMb > 0 && p.pssMb != null ? Math.min(100, (p.pssMb / p.rssMb) * 100) : 0;
                const labelTag = p.role === 'Master' ? 'M' : `P${pIdx}`;

                return (
                  <g
                    key={`proc-${p.pid}`}
                    data-topo-node="true"
                    className="cursor-pointer"
                    onClick={(e) => {
                      if (panStateRef.current.moved) return;
                      e.stopPropagation();
                      setSelectedPid(p.pid);
                      if (p.threads[0]) onSelectThread(p.threads[0].key);
                    }}
                    onDoubleClick={(e) => {
                      e.stopPropagation();
                      setSelectedPid(p.pid);
                      handleFocusNode(p.pid);
                    }}
                    onMouseEnter={() =>
                      setHoverPreview({
                        kind: 'process',
                        title: `[${p.role}] PID ${p.pid}`,
                        subtitle: `CPU ${p.cpuPct?.toFixed(1) ?? '—'}% · PSS ${p.pssMb?.toFixed(1) ?? '—'} MB · RSS ${p.rssMb.toFixed(1)} MB`,
                        detail: `${p.statusSummary} — ${p.cmdline}`,
                        accent,
                      })
                    }
                    onMouseLeave={() => setHoverPreview(null)}
                  >
                    <rect
                      x={pp.x}
                      y={pp.y}
                      width={pp.w}
                      height={pp.h}
                      rx={12}
                      fill="url(#procCardBg)"
                      stroke={isSelected ? '#FAFAFA' : accent}
                      strokeOpacity={isSelected ? 0.72 : 0.45}
                      strokeWidth={isSelected ? 1.6 : 1.1}
                    />
                    {/* Top severity hairline bar */}
                    <rect
                      x={pp.x + 14}
                      y={pp.y}
                      width={pp.w - 28}
                      height={2.5}
                      rx={1.25}
                      fill={accent}
                    />

                    {/* Process Monogram */}
                    <circle
                      cx={pp.x + 24}
                      cy={pp.y + 25}
                      r={12}
                      fill="#18181D"
                      stroke={accent}
                      strokeOpacity={0.8}
                      strokeWidth={1.25}
                    />
                    <text
                      x={pp.x + 24}
                      y={pp.y + 29}
                      textAnchor="middle"
                      fill="#FAFAFA"
                      fontSize={10.5}
                      fontWeight={700}
                      fontFamily="JetBrains Mono, monospace"
                    >
                      {labelTag}
                    </text>

                    <text
                      x={pp.x + 44}
                      y={pp.y + 24}
                      fill="#FAFAFA"
                      fontSize={12.5}
                      fontWeight={600}
                      fontFamily="JetBrains Mono, monospace"
                    >
                      [{p.role}] PID {p.pid}
                    </text>
                    <text
                      x={pp.x + 44}
                      y={pp.y + 40}
                      fill="#A1A1AA"
                      fontSize={10.5}
                    >
                      {clip(p.statusSummary, lang === 'en' ? 32 : 22)}
                    </text>

                    {/* CPU telemetry bar */}
                    <text
                      x={pp.x + 14}
                      y={pp.y + 64}
                      fill="#71717A"
                      fontSize={10}
                      fontFamily="JetBrains Mono, monospace"
                    >
                      CPU
                    </text>
                    <text
                      x={pp.x + 44}
                      y={pp.y + 64}
                      fill={(p.cpuPct ?? 0) >= 60 ? '#FB7185' : '#F4F4F5'}
                      fontSize={10.5}
                      fontWeight={600}
                      fontFamily="JetBrains Mono, monospace"
                    >
                      {p.cpuPct?.toFixed(1) ?? '—'}%
                    </text>
                    <rect
                      x={pp.x + 92}
                      y={pp.y + 57}
                      width={pp.w - 106}
                      height={5.5}
                      rx={2.75}
                      fill="#23232A"
                    />
                    <rect
                      x={pp.x + 92}
                      y={pp.y + 57}
                      width={((pp.w - 106) * cpuBarW) / 100}
                      height={5.5}
                      rx={2.75}
                      fill={(p.cpuPct ?? 0) >= 60 ? '#F43F5E' : '#10B981'}
                    />

                    {/* PSS / RSS telemetry bar */}
                    <text
                      x={pp.x + 14}
                      y={pp.y + 84}
                      fill="#71717A"
                      fontSize={10}
                      fontFamily="JetBrains Mono, monospace"
                    >
                      PSS
                    </text>
                    <text
                      x={pp.x + 44}
                      y={pp.y + 84}
                      fill="#FAFAFA"
                      fontSize={10.5}
                      fontWeight={600}
                      fontFamily="JetBrains Mono, monospace"
                    >
                      {p.pssMb?.toFixed(0) ?? '—'}M
                    </text>
                    <rect
                      x={pp.x + 92}
                      y={pp.y + 77}
                      width={pp.w - 106}
                      height={5.5}
                      rx={2.75}
                      fill="#23232A"
                    />
                    <rect
                      x={pp.x + 92}
                      y={pp.y + 77}
                      width={((pp.w - 106) * memRatio) / 100}
                      height={5.5}
                      rx={2.75}
                      fill={p.memDeltaMb >= 4 ? '#F43F5E' : '#38BDF8'}
                    />

                    {/* Divider & Tabular Footer */}
                    <line
                      x1={pp.x + 14}
                      y1={pp.y + 96}
                      x2={pp.x + pp.w - 14}
                      y2={pp.y + 96}
                      stroke="rgba(255,255,255,0.06)"
                    />
                    <text
                      x={pp.x + 14}
                      y={pp.y + 113}
                      fill="#71717A"
                      fontSize={10}
                      fontFamily="JetBrains Mono, monospace"
                    >
                      {t('topoProcMetrics', { th: p.numThreads, fd: p.openFds ?? '—', tcp: p.tcpConns ?? '—' }).replace('FD', payload.meta.platform === 'Windows' ? 'Handles' : 'FD')}
                    </text>
                    {p.memDeltaMb >= 4 && (
                      <text
                        x={pp.x + pp.w - 14}
                        y={pp.y + 113}
                        textAnchor="end"
                        fill="#FB7185"
                        fontSize={10}
                        fontWeight={600}
                        fontFamily="JetBrains Mono, monospace"
                      >
                        +{p.memDeltaMb.toFixed(0)}M
                      </text>
                    )}
                  </g>
                );
              })}

              {/* 4. Thread Nodes & Vertical Call-Stack Chain Nodes */}
              {layout.placedProcs.map((pp) =>
                pp.threads.map((pt) => {
                  const th = pt.thread;
                  const stroke = stateStroke(th.state);
                  const tCol = stateTextColor(th.state);
                  const isSel = selectedThreadKey === th.key;

                  return (
                    <g key={`th-group-${th.key}`}>
                      {/* Thread Node */}
                      <g
                        data-topo-node="true"
                        className="cursor-pointer"
                        onClick={(e) => {
                          if (panStateRef.current.moved) return;
                          e.stopPropagation();
                          setSelectedPid(th.pid);
                          onSelectThread(th.key);
                        }}
                        onDoubleClick={(e) => {
                          e.stopPropagation();
                          setSelectedPid(th.pid);
                          onSelectThread(th.key);
                          handleFocusNode(th.pid, th.key);
                        }}
                        onMouseEnter={() =>
                          setHoverPreview({
                            kind: 'thread',
                            title: `${th.name} (TID ${th.tid})`,
                            subtitle: `${th.stateLabel} · ${th.topFunc} · ${th.topLocation}`,
                            detail: th.whatDoing,
                            accent: stroke,
                          })
                        }
                        onMouseLeave={() => setHoverPreview(null)}
                      >
                        <rect
                          x={pt.x}
                          y={pt.y}
                          width={pt.w}
                          height={pt.h}
                          rx={10}
                          fill={isSel ? '#1A1A21' : 'url(#threadCardBg)'}
                          stroke={isSel ? '#FAFAFA' : stroke}
                          strokeOpacity={isSel ? 0.85 : th.state === 3 ? 0.35 : 0.72}
                          strokeWidth={isSel ? 1.75 : 1.1}
                        />

                        {/* Status dot + Thread name */}
                        <circle cx={pt.x + 14} cy={pt.y + 21} r={4} fill={stroke} />
                        <text
                          x={pt.x + 24}
                          y={pt.y + 25}
                          fill={th.state === 3 ? '#A1A1AA' : '#FAFAFA'}
                          fontSize={11.5}
                          fontWeight={600}
                          fontFamily="JetBrains Mono, monospace"
                        >
                          {clip(th.name, 16)}
                        </text>

                        {/* Live state label */}
                        <text
                          x={pt.x + pt.w - 11}
                          y={pt.y + 25}
                          textAnchor="end"
                          fill={tCol}
                          fontSize={10}
                          fontWeight={600}
                        >
                          {clip(th.stateLabel, lang === 'en' ? 16 : 10)}
                        </text>

                        {/* Plain-language activity narration */}
                        <text
                          x={pt.x + 12}
                          y={pt.y + 47}
                          fill={th.state === 3 ? '#71717A' : '#E4E4E7'}
                          fontSize={10.5}
                        >
                          {clip(th.whatDoing, lang === 'en' ? 30 : 21)}
                        </text>

                        {/* Top executing function + loop tag */}
                        <text
                          x={pt.x + 12}
                          y={pt.y + 67}
                          fill="#71717A"
                          fontSize={10}
                          fontFamily="JetBrains Mono, monospace"
                        >
                          {clip(
                            `${th.topFunc}${th.isLooping ? ` · ${th.loopLabel}` : ''}`,
                            lang === 'en' ? 32 : 25
                          )}
                        </text>
                      </g>

                      {/* Vertical Call-Stack Nodes below this Thread */}
                      {pt.frames.map((pf, fIdx) => {
                        const fr = pf.step.frame;
                        const fCol = catColor(fr.category);
                        const isLeaf = fIdx === pt.frames.length - 1 && th.state !== 3;
                        const shortFile = fr.file.split('/').slice(-1)[0] || fr.file;
                        const layerTag =
                          tSubTag(lang, fr.subTag) || (isLeaf ? t('topoLeafTag') : '');
                        return (
                          <g
                            key={`frame-${th.key}-${fIdx}`}
                            data-topo-node="true"
                            className="cursor-pointer"
                            onClick={(e) => {
                              if (panStateRef.current.moved) return;
                              e.stopPropagation();
                              setSelectedPid(th.pid);
                              onSelectThread(th.key,fr.id);
                            }}
                            onMouseEnter={() =>
                              setHoverPreview({
                                kind: 'frame',
                                title: `${fr.func}()`,
                                subtitle: `${fr.file}:${fr.line}`,
                                detail: layerTag || t('topoLeafTag'),
                                accent: fCol,
                              })
                            }
                            onMouseLeave={() => setHoverPreview(null)}
                          >
                            <rect
                              x={pf.x}
                              y={pf.y}
                              width={pf.w}
                              height={pf.h}
                              rx={8}
                              fill={
                                fr.category === 4
                                  ? 'rgba(244,63,94,0.13)'
                                  : fr.category === 0
                                    ? 'rgba(16,185,129,0.10)'
                                    : fr.category === 2 || fr.category === 3
                                      ? 'rgba(245,158,11,0.10)'
                                      : '#0E0E13'
                              }
                              stroke={pf.step.changed ? '#FAFAFA' : fCol}
                              strokeOpacity={pf.step.changed ? 0.72 : isLeaf ? 0.85 : 0.35}
                              strokeWidth={pf.step.changed || isLeaf ? 1.35 : 1}
                            />
                            <circle cx={pf.x + 11} cy={pf.y + 15} r={2.8} fill={fCol} />
                            <text
                              x={pf.x + 20}
                              y={pf.y + 18.5}
                              fill="#F4F4F5"
                              fontSize={11}
                              fontWeight={fr.category === 0 || isLeaf ? 600 : 500}
                              fontFamily="JetBrains Mono, monospace"
                            >
                              {clip(`${fr.func}()`, 23)}
                            </text>
                            <text
                              x={pf.x + 11}
                              y={pf.y + 36}
                              fill="#71717A"
                              fontSize={9.5}
                              fontFamily="JetBrains Mono, monospace"
                            >
                              {clip(`${shortFile}:${fr.line}`, 19)}
                            </text>
                            <text
                              x={pf.x + pf.w - 9}
                              y={pf.y + 36}
                              textAnchor="end"
                              fill={fCol}
                              fontSize={9.5}
                              fontWeight={500}
                            >
                              {clip(layerTag, lang === 'en' ? 14 : 10)}
                            </text>
                          </g>
                        );
                      })}

                      {/* Subtle "+N Python / pip frames hidden" cap when system/lib frames are collapsed */}
                      {pt.hiddenFrameCount > 0 && pt.frames.length > 0 && (
                        <text
                          x={pt.cx}
                          y={pt.frames[pt.frames.length - 1].y + pt.frames[pt.frames.length - 1].h + 15}
                          textAnchor="middle"
                          fill="#71717A"
                          fontSize={9.5}
                          fontFamily="JetBrains Mono, monospace"
                        >
                          {showSystemLibs
                            ? t('topoMoreFrames', { n: pt.hiddenFrameCount })
                            : t('topoHiddenLibFrames', { n: pt.hiddenFrameCount })}
                        </text>
                      )}
                    </g>
                  );
                })
              )}
            </g>
          </svg>
        )}

        {/* Top-Left Subtle Interaction Hint */}
        <div
          data-topo-hud="true"
          className="pointer-events-none absolute top-3 left-3.5 text-[11px] text-zinc-500 bg-[#0B0B0E]/80 backdrop-blur-sm border border-white/[0.07] rounded-md px-2.5 py-1"
        >
          {t('topoHintPanZoom')}
        </div>

        {/* Top-Right Non-Blocking Hover Detail Preview */}
        {hoverPreview && (
          <div
            data-topo-hud="true"
            className="pointer-events-none absolute top-3 right-3.5 max-w-sm rounded-lg border border-white/[0.12] bg-[#111114]/95 backdrop-blur-md px-3.5 py-2.5 shadow-xl"
          >
            <div className="flex items-center gap-2 text-xs font-mono font-semibold text-zinc-100">
              <span
                className="w-2 h-2 rounded-full shrink-0"
                style={{ backgroundColor: hoverPreview.accent }}
              />
              <span className="truncate">{hoverPreview.title}</span>
            </div>
            <div className="mt-1 text-[11px] font-mono text-zinc-400 break-all">
              {hoverPreview.subtitle}
            </div>
            <div className="mt-1 text-[11.5px] text-zinc-300 leading-snug line-clamp-2">
              {hoverPreview.detail}
            </div>
          </div>
        )}

        {/* Bottom-Left Floating Zoom, Fit, Focus & Fullscreen Control Dock */}
        <div
          data-topo-hud="true"
          className="absolute bottom-3.5 left-3.5 inline-flex items-center gap-1 rounded-lg border border-white/[0.1] bg-[#111114]/92 backdrop-blur-md p-1 shadow-lg"
        >
          <button
            type="button"
            onClick={() => handleZoomBy(1 / 1.22)}
            aria-label={t('topoZoomOut')}
            title={t('topoZoomOut')}
            className="w-8 h-8 inline-flex items-center justify-center rounded-md text-zinc-300 hover:text-white hover:bg-white/[0.08] transition-colors cursor-pointer"
          >
            <Minus className="w-3.5 h-3.5" />
          </button>

          <button
            type="button"
            data-testid="topo-zoom-readout"
            onClick={handleResetScale}
            aria-label={t('topoZoomReset')}
            title={t('topoZoomReset')}
            className="min-w-[52px] h-8 px-2 inline-flex items-center justify-center rounded-md font-mono text-xs font-medium text-zinc-200 hover:text-white hover:bg-white/[0.08] tabular-nums transition-colors cursor-pointer"
          >
            {zoomPct}%
          </button>

          <button
            type="button"
            onClick={() => handleZoomBy(1.22)}
            aria-label={t('topoZoomIn')}
            title={t('topoZoomIn')}
            className="w-8 h-8 inline-flex items-center justify-center rounded-md text-zinc-300 hover:text-white hover:bg-white/[0.08] transition-colors cursor-pointer"
          >
            <Plus className="w-3.5 h-3.5" />
          </button>

          <span className="w-px h-4 bg-white/[0.1] mx-0.5" aria-hidden="true" />

          <button
            type="button"
            onClick={handleFitView}
            aria-label={t('topoFitView')}
            title={t('topoFitView')}
            className="h-8 px-2.5 inline-flex items-center gap-1.5 rounded-md text-xs font-medium text-zinc-300 hover:text-white hover:bg-white/[0.08] transition-colors whitespace-nowrap cursor-pointer"
          >
            <Scan className="w-3.5 h-3.5" />
            <span className="hidden sm:inline">{t('topoFitView')}</span>
          </button>

          <button
            type="button"
            onClick={() => handleFocusNode()}
            aria-label={t('topoFocusActive')}
            title={t('topoFocusActive')}
            className="h-8 px-2.5 inline-flex items-center gap-1.5 rounded-md text-xs font-medium text-zinc-300 hover:text-white hover:bg-white/[0.08] transition-colors whitespace-nowrap cursor-pointer"
          >
            <Crosshair className="w-3.5 h-3.5" />
            <span className="hidden md:inline">{t('topoFocusActive')}</span>
          </button>
        </div>

        {/* Bottom-Right Interactive Radar Minimap */}
        {layout.placedProcs.length > 0 && viewportSize.h > 360 && viewportSize.w > 620 && (
          <div
            data-topo-hud="true"
            data-testid="topology-minimap"
            className="hidden sm:block absolute bottom-3.5 right-3.5 rounded-lg border border-white/[0.1] bg-[#0B0B0F]/92 backdrop-blur-md p-1.5 shadow-lg"
          >
            <svg
              width={MINIMAP_W}
              height={MINIMAP_H}
              className="block rounded cursor-crosshair"
              role="img"
              aria-label={t('topoMinimapAria')}
              onPointerDown={(e) => {
                e.stopPropagation();
                minimapDragRef.current = true;
                e.currentTarget.setPointerCapture(e.pointerId);
                panFromMinimapEvent(e);
              }}
              onPointerMove={(e) => {
                if (!minimapDragRef.current) return;
                e.stopPropagation();
                panFromMinimapEvent(e);
              }}
              onPointerUp={(e) => {
                minimapDragRef.current = false;
                if (e.currentTarget.hasPointerCapture(e.pointerId)) {
                  e.currentTarget.releasePointerCapture(e.pointerId);
                }
              }}
            >
              <rect width={MINIMAP_W} height={MINIMAP_H} fill="#07070A" rx={4} />
              <g transform={`translate(${minimapOffX}, ${minimapOffY}) scale(${minimapScale})`}>
                {layout.placedProcs.map((pp) => {
                  const accent = procSeverityAccent(pp.proc.severity);
                  return (
                    <g key={`mm-${pp.proc.pid}`}>
                      <rect
                        x={pp.boxX}
                        y={pp.boxY}
                        width={pp.boxW}
                        height={pp.boxH}
                        rx={14}
                        fill="rgba(255,255,255,0.04)"
                        stroke="rgba(255,255,255,0.12)"
                        strokeWidth={1 / minimapScale}
                      />
                      <rect
                        x={pp.x}
                        y={pp.y}
                        width={pp.w}
                        height={pp.h}
                        rx={10}
                        fill={accent}
                        fillOpacity={0.75}
                      />
                      {pp.threads.map((pt) => (
                        <g key={`mm-th-${pt.thread.key}`}>
                          <rect
                            x={pt.x}
                            y={pt.y}
                            width={pt.w}
                            height={pt.h}
                            rx={8}
                            fill={stateStroke(pt.thread.state)}
                            fillOpacity={pt.thread.state === 3 ? 0.35 : 0.85}
                          />
                          {pt.frames.map((pf, fi) => (
                            <rect
                              key={`mm-fr-${pt.thread.key}-${fi}`}
                              x={pf.x}
                              y={pf.y}
                              width={pf.w}
                              height={pf.h}
                              rx={6}
                              fill={catColor(pf.step.frame.category)}
                              fillOpacity={0.5}
                            />
                          ))}
                        </g>
                      ))}
                    </g>
                  );
                })}
              </g>
              {/* Active Viewport Lens Rectangle */}
              <rect
                x={minimapViewportRect.x}
                y={minimapViewportRect.y}
                width={minimapViewportRect.w}
                height={minimapViewportRect.h}
                rx={3}
                fill="rgba(250,250,250,0.09)"
                stroke="#FAFAFA"
                strokeOpacity={0.85}
                strokeWidth={1.25}
              />
            </svg>
          </div>
        )}
      </div>

      {/* Synchronized Live Node Telemetry Footer */}
      {focusedInfo && (
        <div className="px-5 py-3 bg-[#0D0D10] border-t border-white/[0.06] flex flex-wrap items-center justify-between gap-4 text-xs">
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1 min-w-0">
            <span className="text-zinc-500 whitespace-nowrap">{t('topoFocusedNode')}</span>
            <span className="font-mono font-semibold text-zinc-100 whitespace-nowrap">
              [{focusedInfo.proc.role}] PID {focusedInfo.proc.pid}
              {focusedInfo.thread ? ` → ${focusedInfo.thread.name}` : ''}
            </span>
            <span className="text-zinc-700">·</span>
            <span className="text-zinc-300 truncate">
              {focusedInfo.thread ? focusedInfo.thread.whatDoing : focusedInfo.proc.statusSummary}
            </span>
          </div>

          <div className="flex flex-wrap items-center gap-4 font-mono tabular-nums text-[11.5px] shrink-0">
            <span className="text-zinc-400">
              CPU <strong className="text-zinc-100">{focusedInfo.proc.cpuPct?.toFixed(1) ?? '—'}%</strong>
            </span>
            <span className="text-zinc-400">
              {t('topoRealPss')}{' '}
              <strong className="text-emerald-400">{focusedInfo.proc.pssMb?.toFixed(1) ?? '—'} MB</strong>
            </span>
            <span className="text-zinc-400">
              {t('topoApparentRss')}{' '}
              <strong className="text-zinc-200">{focusedInfo.proc.rssMb.toFixed(1)} MB</strong>
            </span>
            <span className="text-zinc-400">
              {t('topoMemPattern')}{' '}
              <strong
                className={
                  focusedInfo.proc.memPatternCode === 'accumulation'
                    ? 'text-rose-400'
                    : focusedInfo.proc.memPatternCode === 'duplicate_definition'
                      ? 'text-amber-400'
                      : 'text-emerald-400'
                }
              >
                {focusedInfo.proc.memPatternLabel}
              </strong>
            </span>
            {onOpenMemory && (
              <button
                type="button"
                onClick={() => {
                  setIsFullscreen(false);
                  onOpenMemory();
                }}
                className="inline-flex items-center gap-0.5 font-sans font-medium text-zinc-100 hover:text-white cursor-pointer whitespace-nowrap"
              >
                {t('topoViewMem')}
                <ArrowUpRight className="w-3.5 h-3.5 text-zinc-400" />
              </button>
            )}
          </div>
        </div>
      )}
    </section>
  );
}
