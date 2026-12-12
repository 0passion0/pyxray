import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import {
  ChevronLeft,
  ChevronRight,
  Pause,
  Play,
  Scan,
  ZoomIn,
  ZoomOut,
  SkipBack,
  SkipForward,
  Repeat,
} from 'lucide-react';
import type { PyXrayReportPayload as Report, DiagnosticFinding } from '../types/pyxray';
import { getSwimlaneCellColor } from '../utils/replayEngine';
import { clamp, seconds, useText } from '../utils/studio';
import { useI18n } from '../utils/I18nContext';

const label = 144,
  row = 21;
type Props = {
  data: Report;
  index: number;
  thread: string;
  seek: (n: number, k?: string, auto?: boolean) => void;
  play: boolean;
  toggle: () => void;
  following: boolean;
  live: boolean;
  follow: () => void;
  jump: (f: DiagnosticFinding, n?: number) => void;
  range: [number, number] | null;
  setRange: (r: [number, number] | null) => void;
};

export function Timeline({
  data,
  index,
  thread,
  seek,
  play,
  toggle,
  following,
  live,
  follow,
  jump,
  range,
  setRange,
}: Props) {
  const txt = useText(),
    { pick } = useI18n();
  const canvas = useRef<HTMLCanvasElement>(null),
    box = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(760),
    [scroll, setScroll] = useState(0);
  const [speed, setSpeed] = useState(1),
    [loop, setLoop] = useState(false);
  const drag = useRef<{ anchor: number; select: boolean } | null>(null);
  const [selection, setSelection] = useState<number[] | null>(null);
  const snaps = data.snapshots,
    last = snaps.length - 1;
  const lo = clamp(range?.[0] ?? 0, 0, last),
    hi = clamp(range?.[1] ?? last, lo, last);
  const step = Math.max(1, data.meta.sampleIntervalMs);
  const start = snaps[lo].t,
    end = snaps[hi].t + step,
    span = end - start;
  const h = clamp(data.threads.length, 1, 6) * row;
  const ticks = clamp(Math.floor((width - label) / 72), 2, 6);
  const x = (n: number) => label + ((snaps[n].t - start) / span) * (width - label);
  const markers = useMemo(
    () =>
      data.diagnostics.findings
        .flatMap((f) => {
          const ev = f.evidence;
          if (f.severity === 'info') return [];
          return ev ? (ev.intervals ?? [[ev.index]]).map(([i]) => ({ i, f })) : [];
        })
        .filter((m) => m.i >= 0 && m.i < snaps.length)
        .sort((a, b) => a.i - b.i),
    [data],
  );
  const next = (dir: number) => {
    const list = dir > 0 ? markers : [...markers].reverse();
    const m = list.find((m) => dir * (m.i - index) > 0) ?? list[0];
    if (m) jump(m.f, m.i);
  };
  useLayoutEffect(() => {
    const obs = new ResizeObserver(([r]) =>
      setWidth(Math.max(label + 50, Math.floor(r.contentRect.width))),
    );
    if (box.current) obs.observe(box.current);
    return () => obs.disconnect();
  }, []);
  useEffect(() => {
    const i = data.threads.findIndex((t) => t.key === thread),
      el = box.current;
    if (i >= 0 && el && (i * row < el.scrollTop || (i + 1) * row > el.scrollTop + h))
      el.scrollTop = Math.max(0, i * row - h / 2);
  }, [thread, h]);
  useLayoutEffect(() => {
    const c = canvas.current!;
    const scale = window.devicePixelRatio || 1;
    c.width = width * scale;
    c.height = h * scale;
    const ctx = c.getContext('2d')!;
    ctx.scale(scale, scale);
    ctx.font = '11px ui-monospace,Consolas,monospace';
    ctx.textBaseline = 'middle';
    for (
      let r = Math.floor(scroll / row);
      r < Math.min(data.threads.length, Math.ceil((scroll + h) / row));
      r++
    ) {
      const t = data.threads[r],
        y = r * row - scroll;
      ctx.fillStyle = t.key === thread ? '#163235' : r % 2 ? '#10171f' : '#0d141c';
      ctx.fillRect(0, y, width, row - 1);
      ctx.fillStyle = t.key === thread ? '#66e3ca' : '#9cabbc';
      ctx.fillText(t.pid + '  ' + t.name.slice(0, 13), 9, y + row / 2, label - 16);
      for (let i = lo; i <= hi; i++) {
        const e = snaps[i].th[t.key];
        if (!e) continue;
        const color = getSwimlaneCellColor(e[0], e[2]);
        ctx.fillStyle = color === '#232329' ? '#283441' : color;
        const size = Math.max(
          1,
          ((width - label) * Math.min(step, (snaps[i + 1]?.t ?? end) - snaps[i].t)) / span,
        );
        ctx.fillRect(x(i), y + 4, size + 0.2, row - 8);
      }
    }
  }, [data, thread, width, h, lo, hi, scroll]);
  const timeToIndex = (px: number) => {
    const ms = start + clamp((px - label) / (width - label), 0, 1) * span;
    let l = lo,
      r = hi;
    while (l < r) {
      const m = Math.ceil((l + r) / 2);
      if (snaps[m].t <= ms) l = m;
      else r = m - 1;
    }
    return l;
  };
  const zoom = (factor: number, at = index) => {
    const count = clamp(Math.round((hi - lo + 1) * factor), Math.min(last + 1, 4), last + 1);
    const a = clamp(Math.round(at - ((at - lo) * count) / (hi - lo + 1)), 0, last + 1 - count);
    setRange(count > last ? null : [a, a + count - 1]);
    if (index < a || index >= a + count) seek(at);
  };
  const wheel = useRef<(e: WheelEvent) => void>(() => {});
  wheel.current = (e) => {
    if (!e.ctrlKey && data.threads.length > 6) return;
    e.preventDefault();
    zoom(e.deltaY < 0 ? 0.75 : 1.3, timeToIndex(e.clientX - box.current!.getBoundingClientRect().left));
  };
  useEffect(() => {
    const el = box.current!;
    const handler = (e: WheelEvent) => wheel.current(e);
    el.addEventListener('wheel', handler, { passive: false });
    return () => el.removeEventListener('wheel', handler);
  }, []);
  const tick = useRef(() => {});
  tick.current = () => {
    if (index < hi) seek(index + 1, undefined, true);
    else if (loop) seek(lo, undefined, true);
    else toggle();
  };
  useEffect(() => {
    if (!play) return;
    const id = setTimeout(
      () => tick.current(),
      Math.max(20, ((snaps[index + 1]?.t ?? snaps[index].t + step) - snaps[index].t) / speed),
    );
    return () => clearTimeout(id);
  }, [play, index, speed, hi, loop]);
  const move = (e: React.PointerEvent<HTMLCanvasElement>, first = false) => {
    const r = e.currentTarget.getBoundingClientRect(),
      n = timeToIndex(e.clientX - r.left);
    const k = data.threads[Math.floor((scroll + e.clientY - r.top) / row)]?.key;
    if (first) {
      drag.current = { anchor: n, select: e.shiftKey };
      e.currentTarget.setPointerCapture(e.pointerId);
    }
    if (!drag.current) return;
    if (drag.current.select)
      setSelection([Math.min(n, drag.current.anchor), Math.max(n, drag.current.anchor)]);
    else seek(n, k);
  };
  return (
    <section className="timeline surface">
      <div className="toolbar">
        <b>{txt('线程时间轴', 'Thread timeline')}</b>
        <div className="legend">
          {[
            [txt('执行', 'Active'), '#10B981'],
            [txt('框架', 'Framework'), '#60A5FA'],
            ['I/O', '#F59E0B'],
            [txt('阻塞', 'Blocked'), '#F43F5E'],
            [txt('空闲', 'Idle'), '#425164'],
          ].map(([a, c]) => (
            <span key={a}>
              <i style={{ background: c }} />
              {a}
            </span>
          ))}
        </div>
        <span className="fill" />
        <small className="hint">
          {data.threads.length > 6
            ? txt('Ctrl 滚轮缩放 · Shift 拖动选区', 'Ctrl + wheel · Shift + drag')
            : txt('Shift 拖动选区', 'Shift + drag to select')}
        </small>
        <button className="icon" title={txt('缩小', 'Zoom out')} onClick={() => zoom(1.5)}>
          <ZoomOut />
        </button>
        <button className="icon" title={txt('放大', 'Zoom in')} onClick={() => zoom(0.6)}>
          <ZoomIn />
        </button>
        <button className="icon" title={txt('全部时间', 'Fit window')} onClick={() => setRange(null)}>
          <Scan />
        </button>
      </div>
      <div className="ruler">
        <span>{txt('进程 / 线程', 'PID / THREAD')}</span>
        {Array.from({ length: ticks }, (_, i) => (
          <small key={i} style={{ left: label + ((width - label) * i) / ticks }}>
            {seconds(start + (i * span) / ticks)}
          </small>
        ))}
        {markers
          .filter((m, j) => m.i >= lo && m.i <= hi && (!j || m.i !== markers[j - 1].i))
          .map(({ i, f }, j) => (
            <button
              key={j}
              className={'marker ' + f.severity}
              title={pick(f, 'title')}
              style={{ left: x(i) }}
              onClick={() => jump(f, i)}
            />
          ))}
      </div>
      <div className="sheet" style={{ height: h }}>
        <div className="scrollLanes" ref={box} onScroll={(e) => setScroll(e.currentTarget.scrollTop)}>
          <div style={{ height: Math.max(h, data.threads.length * row) }}>
            <canvas
              id="swimlaneCanvas"
              ref={canvas}
              style={{ width, height: h }}
              aria-label={txt('线程活动', 'Thread activity')}
              onPointerDown={(e) => move(e, true)}
              onPointerMove={(e) => move(e)}
              onPointerCancel={() => {
                drag.current = null;
                setSelection(null);
              }}
              onPointerUp={() => {
                if (selection && selection[1] > selection[0]) {
                  setRange([selection[0], selection[1]]);
                  seek(selection[0]);
                }
                setSelection(null);
                drag.current = null;
              }}
            />
          </div>
        </div>
        {index >= lo && index <= hi && <div className="cursor" style={{ left: x(index) }} />}
        {selection && (
          <div
            className="selection"
            style={{ left: x(selection[0]), width: x(selection[1]) - x(selection[0]) }}
          />
        )}
        {!data.threads.length && (
          <div className="empty overlay">{txt('无调用栈数据', 'No thread data')}</div>
        )}
      </div>
      <div className="transport">
        <button className="play" title={txt('播放 / 暂停', 'Play / Pause')} onClick={toggle}>
          {play || following ? <Pause /> : <Play />}
        </button>
        <button
          className="icon"
          disabled={!markers.length}
          title={txt('上个异常', 'Previous event')}
          onClick={() => next(-1)}
        >
          <SkipBack />
        </button>
        <button
          className="icon"
          title={txt('上一帧', 'Previous frame')}
          onClick={() => seek(Math.max(lo, index - 1))}
        >
          <ChevronLeft />
        </button>
        <input
          type="range"
          aria-label={txt('时间轴', 'Timeline')}
          min={lo}
          max={hi}
          value={index}
          onChange={(e) => seek(+e.target.value)}
        />
        <button
          className="icon"
          title={txt('下一帧', 'Next frame')}
          onClick={() => seek(Math.min(hi, index + 1))}
        >
          <ChevronRight />
        </button>
        <button
          className="icon"
          disabled={!markers.length}
          title={txt('下个异常', 'Next event')}
          onClick={() => next(1)}
        >
          <SkipForward />
        </button>
        <code>
          {seconds(snaps[index].t)} <small>/ {seconds(snaps[last].t)}</small>
        </code>
        <select
          aria-label={txt('播放速度', 'Speed')}
          value={speed}
          onChange={(e) => setSpeed(+e.target.value)}
        >
          {[0.5, 1, 2, 5, 10].map((n) => (
            <option key={n} value={n}>
              {n}×
            </option>
          ))}
        </select>
        <button
          className={'icon ' + (loop ? 'chosen' : '')}
          title={txt('循环播放', 'Loop')}
          onClick={() => setLoop(!loop)}
        >
          <Repeat />
        </button>
        {live && (
          <button className={following ? 'chosen' : ''} onClick={follow}>
            {txt('实时', 'Live')}
          </button>
        )}
      </div>
    </section>
  );
}
