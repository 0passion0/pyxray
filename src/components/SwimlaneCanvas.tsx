import { useEffect, useRef, useState } from 'react';
import { Pause, Play, Repeat, SkipBack, SkipForward } from 'lucide-react';
import type { PyXrayReportPayload } from '../types/pyxray';
import { useI18n } from '../utils/I18nContext';
import {
  decodeFrame,
  formatSec,
  getSwimlaneCellColor,
  getThreadStateLabel,
  pickPrimaryUserFrame,
} from '../utils/replayEngine';

interface SwimlaneCanvasProps {
  payload: PyXrayReportPayload;
  currentIndex: number;
  selectedThreadKey: string | null;
  playing: boolean;
  speed: number;
  loop: boolean;
  onIndexChange: (index: number) => void;
  onSelectThread?: (threadKey: string) => void;
  onTogglePlay: () => void;
  onStepPrev: () => void;
  onStepNext: () => void;
  onSpeedChange: (speed: number) => void;
  onToggleLoop: () => void;
}

const LEFT_LABEL_W = 248;
const ROW_H = 34;
const TOP_AXIS_H = 34;
const SPEEDS = [0.5, 1, 2, 5];

function drawRoundedRect(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  w: number,
  h: number,
  r: number
) {
  const radius = Math.min(r, w / 2, h / 2);
  ctx.beginPath();
  ctx.moveTo(x + radius, y);
  ctx.lineTo(x + w - radius, y);
  ctx.quadraticCurveTo(x + w, y, x + w, y + radius);
  ctx.lineTo(x + w, y + h - radius);
  ctx.quadraticCurveTo(x + w, y + h, x + w - radius, y + h);
  ctx.lineTo(x + radius, y + h);
  ctx.quadraticCurveTo(x, y + h, x, y + h - radius);
  ctx.lineTo(x, y + radius);
  ctx.quadraticCurveTo(x, y, x + radius, y);
  ctx.closePath();
  ctx.fill();
}

export function SwimlaneCanvas({
  payload,
  currentIndex,
  selectedThreadKey,
  playing,
  speed,
  loop,
  onIndexChange,
  onSelectThread,
  onTogglePlay,
  onStepPrev,
  onStepNext,
  onSpeedChange,
  onToggleLoop,
}: SwimlaneCanvasProps) {
  const { lang, t } = useI18n();
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const wrapRef = useRef<HTMLDivElement | null>(null);
  const draggingRef = useRef(false);
  const [hoverInfo, setHoverInfo] = useState<{
    x: number;
    y: number;
    timeLabel: string;
    threadLabel: string;
    stateLabel: string;
    stateColor: string;
    frameLabel: string;
  } | null>(null);

  const snapshots = payload.snapshots;
  const threads = payload.threads;
  const maxMs = snapshots.length > 0 ? snapshots[snapshots.length - 1].t : 0;
  const currentMs = snapshots[currentIndex]?.t ?? 0;

  useEffect(() => {
    const draw = () => {
      const canvas = canvasRef.current;
      const wrap = wrapRef.current;
      if (!canvas || !wrap) return;
      const ctx = canvas.getContext('2d');
      if (!ctx) return;

      const cssW = Math.max(760, wrap.clientWidth - 2);
      const cssH = TOP_AXIS_H + Math.max(1, threads.length) * ROW_H + 12;
      const dpr = window.devicePixelRatio || 1;

      canvas.width = Math.floor(cssW * dpr);
      canvas.height = Math.floor(cssH * dpr);
      canvas.style.width = `${cssW}px`;
      canvas.style.height = `${cssH}px`;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

      // Deep carbon canvas
      ctx.fillStyle = '#0A0A0D';
      ctx.fillRect(0, 0, cssW, cssH);

      const plotW = cssW - LEFT_LABEL_W - 22;
      const n = Math.max(1, snapshots.length);
      const cellW = plotW / n;

      // Top time axis band
      ctx.fillStyle = '#111114';
      ctx.fillRect(0, 0, cssW, TOP_AXIS_H);
      ctx.strokeStyle = 'rgba(255, 255, 255, 0.07)';
      ctx.beginPath();
      ctx.moveTo(0, TOP_AXIS_H - 0.5);
      ctx.lineTo(cssW, TOP_AXIS_H - 0.5);
      ctx.stroke();

      // Left rail separator
      ctx.beginPath();
      ctx.moveTo(LEFT_LABEL_W - 8.5, 0);
      ctx.lineTo(LEFT_LABEL_W - 8.5, cssH);
      ctx.stroke();

      ctx.fillStyle = '#71717A';
      ctx.font = '500 11px "DM Sans", sans-serif';
      ctx.fillText(t('swimlaneAxisTitle'), 16, 21);

      const tickCount = 6;
      for (let tk = 0; tk <= tickCount; tk++) {
        const x = LEFT_LABEL_W + (plotW * tk) / tickCount;
        const tVal = (maxMs * tk) / tickCount;
        ctx.fillStyle = '#71717A';
        ctx.font = '400 11px "JetBrains Mono", monospace';
        ctx.fillText(formatSec(tVal), Math.min(cssW - 44, x + 3), 21);
        ctx.strokeStyle = 'rgba(255, 255, 255, 0.04)';
        ctx.beginPath();
        ctx.moveTo(Math.round(x) + 0.5, TOP_AXIS_H);
        ctx.lineTo(Math.round(x) + 0.5, cssH);
        ctx.stroke();
      }

      const roleMap = new Map<number, string>();
      for (const p of payload.processes) {
        roleMap.set(p.pid, p.role);
      }

      for (let r = 0; r < threads.length; r++) {
        const th = threads[r];
        const y = TOP_AXIS_H + r * ROW_H;
        const isSelected = selectedThreadKey === th.key;

        if (isSelected) {
          ctx.fillStyle = 'rgba(255, 255, 255, 0.045)';
          ctx.fillRect(0, y, cssW, ROW_H);
        } else if (r % 2 === 1) {
          ctx.fillStyle = 'rgba(255, 255, 255, 0.012)';
          ctx.fillRect(0, y, cssW, ROW_H);
        }

        // Subtle horizontal row divider
        ctx.strokeStyle = 'rgba(255, 255, 255, 0.035)';
        ctx.beginPath();
        ctx.moveTo(0, y + ROW_H - 0.5);
        ctx.lineTo(cssW, y + ROW_H - 0.5);
        ctx.stroke();

        // Left rail text: PID + Role + Thread Name
        const roleShort = roleMap.get(th.pid) === 'Master' ? 'M' : 'W';
        ctx.fillStyle = roleShort === 'M' ? '#71717A' : '#A1A1AA';
        ctx.font = '500 11px "JetBrains Mono", monospace';
        ctx.fillText(`#${th.pid} ${roleShort}`, 16, y + 21);

        const maxNameLen = 19;
        const cleanName = th.name.length > maxNameLen ? `${th.name.slice(0, maxNameLen - 1)}…` : th.name;
        ctx.fillStyle = isSelected ? '#FAFAFA' : th.isMain ? '#E4E4E7' : '#A1A1AA';
        ctx.font = `${th.isMain || isSelected ? '600' : '400'} 11.5px "JetBrains Mono", monospace`;
        ctx.fillText(cleanName, 92, y + 21);

        // Merge contiguous cells with the same semantic color into sleek rounded spans!
        let segStart = 0;
        while (segStart < snapshots.length) {
          const entry = snapshots[segStart].th[th.key];
          if (!entry) {
            segStart += 1;
            continue;
          }
          const segColor = getSwimlaneCellColor(entry[0], entry[2]);
          const isIdleSeg = entry[0] === 3;
          let segEnd = segStart + 1;
          while (segEnd < snapshots.length) {
            const nextEntry = snapshots[segEnd].th[th.key];
            if (!nextEntry) break;
            if (getSwimlaneCellColor(nextEntry[0], nextEntry[2]) !== segColor) break;
            segEnd += 1;
          }

          const sx = LEFT_LABEL_W + segStart * cellW;
          const sw = Math.max(2.5, (segEnd - segStart) * cellW - 2);
          const barH = isIdleSeg ? 10 : 18;
          const barY = y + (ROW_H - barH) / 2;

          ctx.fillStyle = segColor;
          drawRoundedRect(ctx, sx, barY, sw, barH, isIdleSeg ? 2 : 4);

          // Subtle top inner sheen on active spans for tactile depth
          if (!isIdleSeg && sw > 8) {
            ctx.fillStyle = 'rgba(255, 255, 255, 0.14)';
            ctx.fillRect(sx + 2, barY + 1, sw - 4, 1.2);
          }

          segStart = segEnd;
        }
      }

      // Playhead cursor line + top floating timecap
      if (snapshots.length > 0) {
        const px = LEFT_LABEL_W + (currentIndex + 0.5) * cellW;
        ctx.strokeStyle = 'rgba(250, 250, 250, 0.92)';
        ctx.lineWidth = 1.5;
        ctx.beginPath();
        ctx.moveTo(px, TOP_AXIS_H - 6);
        ctx.lineTo(px, cssH);
        ctx.stroke();

        // Top floating time capsule on axis
        const badgeText = formatSec(currentMs);
        ctx.font = '600 10.5px "JetBrains Mono", monospace';
        const tw = ctx.measureText(badgeText).width + 12;
        const bx = Math.max(LEFT_LABEL_W, Math.min(cssW - tw - 4, px - tw / 2));
        ctx.fillStyle = '#FAFAFA';
        drawRoundedRect(ctx, bx, 6, tw, 20, 4);
        ctx.fillStyle = '#09090B';
        ctx.fillText(badgeText, bx + 6, 19.5);
        ctx.lineWidth = 1;
      }
    };

    draw();
    window.addEventListener('resize', draw);
    return () => window.removeEventListener('resize', draw);
  }, [payload, snapshots, threads, currentIndex, selectedThreadKey, maxMs, currentMs, lang, t]);

  useEffect(() => {
    const onMouseUp = () => {
      draggingRef.current = false;
    };
    window.addEventListener('mouseup', onMouseUp);
    return () => window.removeEventListener('mouseup', onMouseUp);
  }, []);

  const clientXToIndex = (clientX: number): number => {
    const canvas = canvasRef.current;
    if (!canvas || snapshots.length === 0) return 0;
    const rect = canvas.getBoundingClientRect();
    const x = clientX - rect.left - LEFT_LABEL_W;
    const plotW = rect.width - LEFT_LABEL_W - 22;
    if (plotW <= 0) return 0;
    const frac = Math.max(0, Math.min(0.9999, x / plotW));
    return Math.floor(frac * snapshots.length);
  };

  const clientYToThread = (clientY: number) => {
    const canvas = canvasRef.current;
    if (!canvas) return null;
    const rect = canvas.getBoundingClientRect();
    const row = Math.floor((clientY - rect.top - TOP_AXIS_H) / ROW_H);
    if (row < 0 || row >= threads.length) return null;
    return threads[row];
  };

  const handleMouseDown = (e: React.MouseEvent<HTMLCanvasElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const clickedThread = clientYToThread(e.clientY);
    if (clickedThread && onSelectThread) {
      onSelectThread(clickedThread.key);
    }
    if (e.clientX - rect.left >= LEFT_LABEL_W - 8) {
      draggingRef.current = true;
      onIndexChange(clientXToIndex(e.clientX));
    }
  };

  const handleMouseMove = (e: React.MouseEvent<HTMLCanvasElement>) => {
    const idx = clientXToIndex(e.clientX);
    if (draggingRef.current) {
      onIndexChange(idx);
    }
    const th = clientYToThread(e.clientY);
    if (!th || !snapshots[idx]) {
      setHoverInfo(null);
      return;
    }
    const entry = snapshots[idx].th[th.key];
    if (!entry) {
      setHoverInfo(null);
      return;
    }
    const decodedFrames = entry[1].map((fid) => decodeFrame(payload, fid));
    const primaryFrame = pickPrimaryUserFrame(decodedFrames);
    setHoverInfo({
      x: Math.min(window.innerWidth - 360, e.clientX + 16),
      y: Math.min(window.innerHeight - 110, e.clientY + 14),
      timeLabel: `T+${formatSec(snapshots[idx].t)}`,
      threadLabel: `#${th.pid} · ${th.name}`,
      stateLabel: getThreadStateLabel(entry[0], lang),
      stateColor: getSwimlaneCellColor(entry[0], entry[2]),
      frameLabel: primaryFrame
        ? `${primaryFrame.func}()  ${primaryFrame.file}:${primaryFrame.line}`
        : t('idleWait'),
    });
  };

  const progressPct =
    snapshots.length > 1 ? (currentIndex / (snapshots.length - 1)) * 100 : 0;

  return (
    <section className="surface-card rounded-xl overflow-hidden">
      {/* Header + Semantic Legend */}
      <div className="px-5 py-3.5 border-b border-white/[0.06] flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-baseline gap-2.5">
          <h2 className="text-sm font-semibold text-zinc-100">
            {t('swimlaneTitle')}
          </h2>
          <span className="text-xs text-zinc-500">
            {t('swimlaneSub')}
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-4 text-xs text-zinc-400">
          <span className="inline-flex items-center gap-1.5">
            <span className="w-2.5 h-2.5 rounded-[3px] bg-emerald-500 inline-block" aria-hidden="true" />
            {t('legendBiz')}
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="w-2.5 h-2.5 rounded-[3px] bg-blue-400 inline-block" aria-hidden="true" />
            {t('legendFw')}
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="w-2.5 h-2.5 rounded-[3px] bg-amber-500 inline-block" aria-hidden="true" />
            {t('legendIo')}
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="w-2.5 h-2.5 rounded-[3px] bg-rose-500 inline-block" aria-hidden="true" />
            {t('legendBlock')}
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="w-2.5 h-2.5 rounded-[3px] bg-zinc-700 inline-block" aria-hidden="true" />
            {t('legendIdle')}
          </span>
        </div>
      </div>

      {/* High-DPI Swimlane Canvas */}
      <div ref={wrapRef} className="relative overflow-x-auto bg-[#0A0A0D]">
        <canvas
          ref={canvasRef}
          data-testid="swimlane-canvas"
          data-snapshot-index={currentIndex}
          onMouseDown={handleMouseDown}
          onMouseMove={handleMouseMove}
          onMouseLeave={() => setHoverInfo(null)}
          className="block w-full cursor-pointer select-none"
        />
      </div>

      {hoverInfo && (
        <div
          className="fixed z-50 pointer-events-none rounded-lg border border-white/15 bg-[#111114]/95 backdrop-blur-md px-3.5 py-2.5 text-xs shadow-2xl max-w-[360px]"
          style={{ left: hoverInfo.x, top: hoverInfo.y }}
        >
          <div className="flex items-center justify-between gap-4 mb-1">
            <span className="font-mono font-semibold text-zinc-100">{hoverInfo.threadLabel}</span>
            <span className="font-mono text-zinc-400">{hoverInfo.timeLabel}</span>
          </div>
          <div className="flex items-center gap-1.5 text-zinc-300 mb-1">
            <span
              className="w-2 h-2 rounded-[2px] shrink-0"
              style={{ backgroundColor: hoverInfo.stateColor }}
              aria-hidden="true"
            />
            <span>{hoverInfo.stateLabel}</span>
          </div>
          <div className="font-mono text-[11px] text-zinc-400 truncate">{hoverInfo.frameLabel}</div>
        </div>
      )}

      {/* Sleek Studio Transport Control Bar */}
      <div className="px-5 py-3.5 bg-[#0D0D10] border-t border-white/[0.06] flex flex-wrap items-center gap-3">
        <div className="flex items-center gap-1.5 shrink-0">
          <button
            type="button"
            onClick={onTogglePlay}
            aria-label={t('ariaPlay')}
            className="inline-flex items-center gap-1.5 rounded-lg bg-zinc-100 hover:bg-white text-zinc-950 px-3.5 py-1.5 text-xs font-semibold transition-colors whitespace-nowrap shrink-0 cursor-pointer"
          >
            {playing ? <Pause className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5" />}
            {playing ? t('btnPause') : t('btnPlay')}
          </button>

          <button
            type="button"
            onClick={onStepPrev}
            aria-label={t('ariaPrev')}
            title={t('prevFrameTitle')}
            className="inline-flex items-center justify-center rounded-lg border border-white/[0.08] bg-[#18181B] hover:bg-zinc-800 text-zinc-200 px-2.5 py-1.5 text-xs font-medium transition-colors whitespace-nowrap shrink-0 cursor-pointer"
          >
            <SkipBack className="w-3.5 h-3.5" />
          </button>

          <button
            type="button"
            onClick={onStepNext}
            aria-label={t('ariaNext')}
            title={t('nextFrameTitle')}
            className="inline-flex items-center justify-center rounded-lg border border-white/[0.08] bg-[#18181B] hover:bg-zinc-800 text-zinc-200 px-2.5 py-1.5 text-xs font-medium transition-colors whitespace-nowrap shrink-0 cursor-pointer"
          >
            <SkipForward className="w-3.5 h-3.5" />
          </button>
        </div>

        {/* Sleek Range Scrubber with elapsed highlight */}
        <div className="relative flex-1 min-w-[180px] flex items-center">
          <input
            type="range"
            min={0}
            max={Math.max(0, snapshots.length - 1)}
            value={currentIndex}
            onChange={(e) => onIndexChange(Number(e.target.value))}
            aria-label={t('ariaScrubber')}
            className="pyxray-scrubber w-full"
            style={{
              background: `linear-gradient(to right, #e4e4e7 0%, #e4e4e7 ${progressPct}%, #27272a ${progressPct}%, #27272a 100%)`,
              height: '4px',
              borderRadius: '999px',
            }}
          />
        </div>

        <span
          data-testid="replay-clock"
          className="font-mono tabular-nums text-xs text-zinc-200 min-w-[106px] text-right whitespace-nowrap shrink-0"
        >
          {formatSec(currentMs)} <span className="text-zinc-500">/ {formatSec(maxMs)}</span>
        </span>

        <div
          className="inline-flex items-center rounded-lg border border-white/[0.08] bg-[#09090B] p-0.5 shrink-0"
          role="group"
          aria-label={t('ariaSpeedGroup')}
        >
          {SPEEDS.map((s) => (
            <button
              key={s}
              type="button"
              onClick={() => onSpeedChange(s)}
              className={`px-2 py-1 text-[11.5px] font-mono rounded-md transition-colors whitespace-nowrap cursor-pointer ${
                speed === s
                  ? 'bg-zinc-800 text-zinc-50 font-semibold'
                  : 'text-zinc-500 hover:text-zinc-200'
              }`}
            >
              {s}x
            </button>
          ))}
        </div>

        <button
          type="button"
          onClick={onToggleLoop}
          aria-pressed={loop}
          className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-medium transition-colors whitespace-nowrap shrink-0 cursor-pointer ${
            loop
              ? 'border-white/20 bg-zinc-800 text-zinc-100'
              : 'border-white/[0.08] bg-[#18181B] text-zinc-500 hover:text-zinc-200'
          }`}
        >
          <Repeat className="w-3.5 h-3.5" />
          {loop ? t('loopOn') : t('loopOff')}
        </button>
      </div>
    </section>
  );
}
