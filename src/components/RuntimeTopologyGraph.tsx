import { useMemo, useState } from 'react';
import { ArrowUpRight } from 'lucide-react';
import type { PyXrayReportPayload } from '../types/pyxray';
import { useI18n } from '../utils/I18nContext';
import { tSubTag } from '../utils/i18n';
import {
  buildTopologyModel,
  type TopologyProcessNode,
  type TopologyThreadNode,
} from '../utils/topologyLayout';

interface RuntimeTopologyGraphProps {
  payload: PyXrayReportPayload;
  currentIndex: number;
  selectedThreadKey: string | null;
  onSelectThread: (threadKey: string) => void;
  onOpenMemory?: () => void;
}

function stateStroke(state: number): string {
  if (state === 5 || state === 4 || state === 2) return '#F43F5E';
  if (state === 1) return '#F59E0B';
  if (state === 0) return '#10B981';
  return '#3F3F46';
}

function stateTextColor(state: number): string {
  if (state === 5 || state === 4 || state === 2) return '#FB7185';
  if (state === 1) return '#FBBF24';
  if (state === 0) return '#34D399';
  return '#71717A';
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

  const model = useMemo(
    () => buildTopologyModel(payload, currentIndex, lang),
    [payload, currentIndex, lang]
  );

  // Compute clean SVG topology layout matching the sketch:
  // Top row: Concurrent Process Nodes (P1 —— 并发 —— P2 —— 并发 —— P3)
  // Middle row: Branching Thread Nodes with directional arrows & self-loop arcs (↻)
  // Bottom chains: Vertical Call-Stack nodes beneath each thread
  const layout = useMemo(() => {
    const PROC_W = 248;
    const PROC_H = 114;
    const THREAD_W = 210;
    const THREAD_H = 74;
    const THREAD_GAP = 24;
    const PROC_GAP = 56;
    const FRAME_W = 186;
    const FRAME_H = 42;
    const FRAME_GAP = 14;
    const PAD_X = 36;
    const PROC_Y = 34;
    const THREAD_Y = PROC_Y + PROC_H + 54;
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
    }

    interface PlacedProcess {
      x: number;
      y: number;
      w: number;
      h: number;
      cx: number;
      proc: TopologyProcessNode;
      threads: PlacedThread[];
    }

    const placedProcs: PlacedProcess[] = [];
    let cursorX = PAD_X;
    let maxBottom = THREAD_Y + THREAD_H + 40;

    for (const proc of model.processes) {
      const visibleThreads = showIdleThreads
        ? proc.threads
        : proc.threads.filter((t) => t.state !== 3 || t.key === selectedThreadKey);
      const list = visibleThreads.length > 0 ? visibleThreads : proc.threads.slice(0, 1);

      const groupW = Math.max(
        PROC_W,
        list.length * THREAD_W + Math.max(0, list.length - 1) * THREAD_GAP
      );
      const procX = cursorX + (groupW - PROC_W) / 2;
      const procCx = procX + PROC_W / 2;

      const threadsTotalW = list.length * THREAD_W + Math.max(0, list.length - 1) * THREAD_GAP;
      let tx = cursorX + (groupW - threadsTotalW) / 2;

      const placedThreads: PlacedThread[] = [];
      for (const th of list) {
        const tCx = tx + THREAD_W / 2;
        const frames: PlacedFrame[] = [];
        let fy = FRAME_START_Y;
        // For idle threads show 1 compact waiting node; active threads expand vertical call chain
        const chainToRender = th.state === 3 ? th.chain.slice(0, 1) : th.chain;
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
        if (frames.length > 0) {
          maxBottom = Math.max(maxBottom, frames[frames.length - 1].y + FRAME_H + 26);
        }
        placedThreads.push({
          x: tx,
          y: THREAD_Y,
          w: THREAD_W,
          h: THREAD_H,
          cx: tCx,
          thread: th,
          frames,
        });
        tx += THREAD_W + THREAD_GAP;
      }

      placedProcs.push({
        x: procX,
        y: PROC_Y,
        w: PROC_W,
        h: PROC_H,
        cx: procCx,
        proc,
        threads: placedThreads,
      });

      cursorX += groupW + PROC_GAP;
    }

    const totalW = Math.max(960, cursorX - PROC_GAP + PAD_X);
    const totalH = Math.max(360, maxBottom);
    return {
      placedProcs,
      totalW,
      totalH,
      PROC_Y,
      PROC_H,
    };
  }, [model, showIdleThreads, selectedThreadKey]);

  // Determine focused thread / process for the crisp live readout bar
  const focusedInfo = useMemo(() => {
    for (const p of model.processes) {
      for (const t of p.threads) {
        if (t.key === selectedThreadKey) return { proc: p, thread: t };
      }
    }
    if (selectedPid !== null) {
      const p = model.processes.find((x) => x.pid === selectedPid);
      if (p) return { proc: p, thread: p.threads[0] ?? null };
    }
    const firstActive = model.processes
      .flatMap((p) => p.threads.map((t) => ({ proc: p, thread: t })))
      .find((x) => x.thread.state !== 3);
    if (firstActive) return firstActive;
    const fp = model.processes[0];
    return fp ? { proc: fp, thread: fp.threads[0] ?? null } : null;
  }, [model, selectedThreadKey, selectedPid]);

  return (
    <section className="surface-card rounded-xl overflow-hidden">
      {/* Header */}
      <div className="px-5 py-3.5 border-b border-white/[0.06] flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-baseline gap-2.5">
          <h2 className="text-sm font-semibold text-zinc-100">
            {t('topoTitle')}
          </h2>
          <span className="font-mono text-xs text-zinc-500">
            {t('topoSnapMeta', {
              idx: currentIndex + 1,
              total: payload.snapshots.length,
              sec: `${(model.elapsedMs / 1000).toFixed(1)}s`,
            })}
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-4 text-xs">
          <div className="hidden sm:flex items-center gap-3.5 text-zinc-400">
            <span className="inline-flex items-center gap-1.5">
              <span className="w-2.5 h-2.5 rounded-full bg-emerald-500 inline-block" />
              {t('topoLegendBiz')}
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="w-2.5 h-2.5 rounded-full bg-amber-500 inline-block" />
              {t('topoLegendIo')}
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="w-2.5 h-2.5 rounded-full bg-rose-500 inline-block" />
              {t('topoLegendBlock')}
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="w-2.5 h-2.5 rounded-full bg-zinc-600 inline-block" />
              {t('topoLegendIdle')}
            </span>
          </div>

          <label className="inline-flex items-center gap-1.5 text-zinc-400 hover:text-zinc-200 cursor-pointer select-none whitespace-nowrap">
            <input
              type="checkbox"
              checked={showIdleThreads}
              onChange={(e) => setShowIdleThreads(e.target.checked)}
              className="rounded border-zinc-700 bg-zinc-900 accent-zinc-100"
            />
            {t('topoShowIdle')}
          </label>
        </div>
      </div>

      {/* Main Interactive Topology Canvas */}
      <div className="overflow-x-auto bg-[#0A0A0D] relative">
        <svg
          viewBox={`0 0 ${layout.totalW} ${layout.totalH}`}
          className="w-full h-auto block select-none"
          style={{ minWidth: `${Math.min(1180, layout.totalW)}px` }}
          role="img"
          aria-label={t('topoAria')}
        >
          <defs>
            <pattern id="topoDots" width="24" height="24" patternUnits="userSpaceOnUse">
              <circle cx="1" cy="1" r="0.8" fill="rgba(255,255,255,0.045)" />
            </pattern>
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

          {/* Subtle dot grid background */}
          <rect width={layout.totalW} height={layout.totalH} fill="url(#topoDots)" />

          {/* 1. Horizontal "并发" Connectors between Process Nodes (P1 —— 并发 —— P2) */}
          {layout.placedProcs.map((pp, idx) => {
            if (idx === layout.placedProcs.length - 1) return null;
            const next = layout.placedProcs[idx + 1];
            const x1 = pp.x + pp.w;
            const x2 = next.x;
            const y = pp.y + pp.h / 2;
            const midX = (x1 + x2) / 2;
            const label = pp.proc.role === 'Master' ? t('topoMasterConn') : t('topoWorkerConn');
            const badgeW = Math.max(76, label.length * 6.8 + 18);
            return (
              <g key={`conc-${pp.proc.pid}-${next.proc.pid}`}>
                <line
                  x1={x1 + 4}
                  y1={y}
                  x2={x2 - 4}
                  y2={y}
                  stroke="rgba(255,255,255,0.22)"
                  strokeWidth={1.5}
                  strokeDasharray={pp.proc.role === 'Master' ? '5 4' : undefined}
                />
                <rect
                  x={midX - badgeW / 2}
                  y={y - 12}
                  width={badgeW}
                  height={24}
                  rx={6}
                  fill="#111114"
                  stroke="rgba(255,255,255,0.14)"
                />
                <text
                  x={midX}
                  y={y + 4}
                  textAnchor="middle"
                  fill="#D4D4D8"
                  fontSize={11}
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
                  {/* Smooth curved branch from Process to Thread */}
                  <path
                    d={`M ${startX} ${startY} C ${startX} ${midY}, ${endX} ${midY}, ${endX} ${endY}`}
                    fill="none"
                    stroke={stroke}
                    strokeWidth={pt.thread.state === 3 ? 1.2 : 1.75}
                    strokeOpacity={pt.thread.state === 3 ? 0.45 : 0.85}
                    markerEnd={marker}
                  />

                  {/* Self-loop arc (↻) on looping/waiting/blocking thread nodes — directly inspired by sketch! */}
                  {pt.thread.isLooping && (
                    <g opacity={pt.thread.state === 3 ? 0.55 : 0.9}>
                      <path
                        d={`M ${pt.x} ${pt.y + 22} C ${pt.x - 24} ${pt.y + 10}, ${pt.x - 24} ${pt.y + 62}, ${pt.x - 2} ${pt.y + 52}`}
                        fill="none"
                        stroke={stroke}
                        strokeWidth={1.35}
                        strokeDasharray={pt.thread.state === 3 ? '3 3' : undefined}
                        markerEnd={marker}
                      />
                    </g>
                  )}

                  {/* Vertical call chain connectors from Thread down through Stack Frames */}
                  {pt.frames.map((pf, fIdx) => {
                    const fromY = fIdx === 0 ? pt.y + pt.h : pt.frames[fIdx - 1].y + pt.frames[fIdx - 1].h;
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
                        strokeOpacity={0.65}
                        strokeWidth={1.4}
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

          {/* 3. Process Nodes (Top Layer: P1, P2, ...) */}
          {layout.placedProcs.map((pp, pIdx) => {
            const p = pp.proc;
            const accent = procSeverityAccent(p.severity);
            const isSelected = selectedPid === p.pid || focusedInfo?.proc.pid === p.pid;
            const cpuBarW = Math.min(100, Math.max(2, p.cpuPct));
            const labelTag = p.role === 'Master' ? 'M' : `P${pIdx}`;

            return (
              <g
                key={`proc-${p.pid}`}
                className="cursor-pointer"
                onClick={() => {
                  setSelectedPid(p.pid);
                  if (p.threads[0]) onSelectThread(p.threads[0].key);
                }}
              >
                <rect
                  x={pp.x}
                  y={pp.y}
                  width={pp.w}
                  height={pp.h}
                  rx={12}
                  fill="#111114"
                  stroke={isSelected ? '#E4E4E7' : accent}
                  strokeOpacity={isSelected ? 0.55 : 0.45}
                  strokeWidth={isSelected ? 1.6 : 1.1}
                />
                {/* Top status accent line */}
                <rect
                  x={pp.x + 12}
                  y={pp.y}
                  width={pp.w - 24}
                  height={2.5}
                  rx={1.5}
                  fill={accent}
                />

                {/* Process ID & Role Badge */}
                <circle cx={pp.x + 22} cy={pp.y + 24} r={11} fill="#18181B" stroke={accent} strokeWidth={1.2} />
                <text
                  x={pp.x + 22}
                  y={pp.y + 28}
                  textAnchor="middle"
                  fill="#FAFAFA"
                  fontSize={10}
                  fontWeight={700}
                  fontFamily="JetBrains Mono, monospace"
                >
                  {labelTag}
                </text>

                <text
                  x={pp.x + 40}
                  y={pp.y + 23}
                  fill="#FAFAFA"
                  fontSize={12.5}
                  fontWeight={600}
                  fontFamily="JetBrains Mono, monospace"
                >
                  [{p.role}] PID {p.pid}
                </text>
                <text
                  x={pp.x + 40}
                  y={pp.y + 38}
                  fill="#A1A1AA"
                  fontSize={10.5}
                >
                  {clip(p.statusSummary, lang === 'en' ? 30 : 22)}
                </text>

                {/* CPU & Real PSS Memory Strip */}
                <text
                  x={pp.x + 14}
                  y={pp.y + 62}
                  fill="#71717A"
                  fontSize={10}
                  fontFamily="JetBrains Mono, monospace"
                >
                  CPU
                </text>
                <text
                  x={pp.x + 42}
                  y={pp.y + 62}
                  fill={p.cpuPct >= 60 ? '#FB7185' : '#F4F4F5'}
                  fontSize={10.5}
                  fontWeight={600}
                  fontFamily="JetBrains Mono, monospace"
                >
                  {p.cpuPct.toFixed(1)}%
                </text>
                <rect
                  x={pp.x + 86}
                  y={pp.y + 55}
                  width={pp.w - 100}
                  height={6}
                  rx={3}
                  fill="#27272A"
                />
                <rect
                  x={pp.x + 86}
                  y={pp.y + 55}
                  width={((pp.w - 100) * cpuBarW) / 100}
                  height={6}
                  rx={3}
                  fill={p.cpuPct >= 60 ? '#F43F5E' : '#10B981'}
                />

                {/* Real Memory PSS / RSS / Delta + FD/TCP */}
                <text
                  x={pp.x + 14}
                  y={pp.y + 83}
                  fill="#A1A1AA"
                  fontSize={10.5}
                  fontFamily="JetBrains Mono, monospace"
                >
                  PSS <tspan fill="#FAFAFA" fontWeight={600}>{p.pssMb.toFixed(0)}M</tspan>
                  <tspan fill="#52525B"> / </tspan>
                  RSS {p.rssMb.toFixed(0)}M
                  {p.memDeltaMb >= 4 && (
                    <tspan fill="#FB7185" fontWeight={600}> +{p.memDeltaMb.toFixed(0)}M</tspan>
                  )}
                </text>

                <text
                  x={pp.x + 14}
                  y={pp.y + 101}
                  fill="#71717A"
                  fontSize={10}
                  fontFamily="JetBrains Mono, monospace"
                >
                  {t('topoProcMetrics', { th: p.numThreads, fd: p.openFds, tcp: p.tcpConns })}
                </text>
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
                    className="cursor-pointer"
                    onClick={() => {
                      setSelectedPid(th.pid);
                      onSelectThread(th.key);
                    }}
                  >
                    <rect
                      x={pt.x}
                      y={pt.y}
                      width={pt.w}
                      height={pt.h}
                      rx={10}
                      fill={isSel ? '#18181B' : '#111114'}
                      stroke={isSel ? '#FAFAFA' : stroke}
                      strokeOpacity={isSel ? 0.8 : th.state === 3 ? 0.35 : 0.75}
                      strokeWidth={isSel ? 1.6 : 1.1}
                    />

                    {/* Status dot + Thread name */}
                    <circle cx={pt.x + 14} cy={pt.y + 20} r={4} fill={stroke} />
                    <text
                      x={pt.x + 24}
                      y={pt.y + 24}
                      fill={th.state === 3 ? '#A1A1AA' : '#FAFAFA'}
                      fontSize={11.5}
                      fontWeight={600}
                      fontFamily="JetBrains Mono, monospace"
                    >
                      {clip(th.name, 16)}
                    </text>

                    {/* Live state label */}
                    <text
                      x={pt.x + pt.w - 10}
                      y={pt.y + 24}
                      textAnchor="end"
                      fill={tCol}
                      fontSize={10}
                      fontWeight={600}
                    >
                      {th.stateLabel}
                    </text>

                    {/* What it's doing right now */}
                    <text
                      x={pt.x + 12}
                      y={pt.y + 44}
                      fill={th.state === 3 ? '#71717A' : '#D4D4D8'}
                      fontSize={10.5}
                    >
                      {clip(th.whatDoing, lang === 'en' ? 28 : 20)}
                    </text>

                    {/* Top executing function + loop tag */}
                    <text
                      x={pt.x + 12}
                      y={pt.y + 62}
                      fill="#71717A"
                      fontSize={10}
                      fontFamily="JetBrains Mono, monospace"
                    >
                      {clip(
                        `${th.topFunc}${th.isLooping ? ` · ${th.loopLabel}` : ''}`,
                        lang === 'en' ? 30 : 24
                      )}
                    </text>
                  </g>

                  {/* Vertical Call-Stack Nodes below this Thread */}
                  {pt.frames.map((pf, fIdx) => {
                    const fr = pf.step.frame;
                    const fCol = catColor(fr.category);
                    const isLeaf = fIdx === pt.frames.length - 1 && th.state !== 3;
                    const shortFile = fr.file.split('/').slice(-1)[0] || fr.file;
                    return (
                      <g
                        key={`frame-${th.key}-${fIdx}`}
                        className="cursor-pointer"
                        onClick={() => {
                          setSelectedPid(th.pid);
                          onSelectThread(th.key);
                        }}
                      >
                        <rect
                          x={pf.x}
                          y={pf.y}
                          width={pf.w}
                          height={pf.h}
                          rx={8}
                          fill={
                            fr.category === 4
                              ? 'rgba(244,63,94,0.12)'
                              : fr.category === 0
                                ? 'rgba(16,185,129,0.10)'
                                : fr.category === 2 || fr.category === 3
                                  ? 'rgba(245,158,11,0.10)'
                                  : '#0E0E12'
                          }
                          stroke={pf.step.changed ? '#FAFAFA' : fCol}
                          strokeOpacity={pf.step.changed ? 0.65 : isLeaf ? 0.85 : 0.35}
                          strokeWidth={pf.step.changed || isLeaf ? 1.3 : 1}
                        />
                        <text
                          x={pf.x + 10}
                          y={pf.y + 17}
                          fill="#F4F4F5"
                          fontSize={11}
                          fontWeight={fr.category === 0 || isLeaf ? 600 : 500}
                          fontFamily="JetBrains Mono, monospace"
                        >
                          {clip(`${fr.func}()`, 22)}
                        </text>
                        <text
                          x={pf.x + 10}
                          y={pf.y + 33}
                          fill="#71717A"
                          fontSize={9.5}
                          fontFamily="JetBrains Mono, monospace"
                        >
                          {clip(`${shortFile}:${fr.line}`, 18)}
                        </text>
                        <text
                          x={pf.x + pf.w - 8}
                          y={pf.y + 33}
                          textAnchor="end"
                          fill={fCol}
                          fontSize={9.5}
                        >
                          {clip(tSubTag(lang, fr.subTag) || (isLeaf ? t('topoLeafTag') : ''), lang === 'en' ? 14 : 10)}
                        </text>
                      </g>
                    );
                  })}
                </g>
              );
            })
          )}
        </svg>
      </div>

      {/* Synchronized Live Node Telemetry Footer */}
      {focusedInfo && (
        <div className="px-5 py-3.5 bg-[#0D0D10] border-t border-white/[0.06] flex flex-wrap items-center justify-between gap-4 text-xs">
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
              CPU <strong className="text-zinc-100">{focusedInfo.proc.cpuPct.toFixed(1)}%</strong>
            </span>
            <span className="text-zinc-400">
              {t('topoRealPss')} <strong className="text-emerald-400">{focusedInfo.proc.pssMb.toFixed(1)} MB</strong>
            </span>
            <span className="text-zinc-400">
              {t('topoApparentRss')} <strong className="text-zinc-200">{focusedInfo.proc.rssMb.toFixed(1)} MB</strong>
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
                onClick={onOpenMemory}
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
