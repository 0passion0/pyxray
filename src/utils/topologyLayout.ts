import type { DecodedFrame, PyXrayReportPayload } from '../types/pyxray';
import { decodeFrame, THREAD_STATE_LABELS } from './replayEngine';

export interface TopologyStackStep {
  frame: DecodedFrame;
  depth: number;
  changed: boolean;
}

export interface TopologyThreadNode {
  key: string;
  pid: number;
  tid: number;
  name: string;
  isMain: boolean;
  state: number;
  stateLabel: string;
  dominantCat: number;
  whatDoing: string;
  isLooping: boolean;
  loopLabel: string;
  topFunc: string;
  topLocation: string;
  chain: TopologyStackStep[];
  totalFrames: number;
  allFrames: DecodedFrame[];
}

export interface TopologyProcessNode {
  pid: number;
  ppid: number;
  role: string;
  cmdline: string;
  cpuPct: number;
  rssMb: number;
  pssMb: number;
  ussMb: number;
  numThreads: number;
  openFds: number;
  tcpConns: number;
  memDeltaMb: number;
  memPatternCode: string;
  memPatternLabel: string;
  statusSummary: string;
  severity: 'critical' | 'warning' | 'active' | 'idle';
  threads: TopologyThreadNode[];
}

export interface TopologyModel {
  timestampMs: number;
  elapsedMs: number;
  processes: TopologyProcessNode[];
}

/** Generate a clear, plain-Chinese "现在在干嘛" description from live thread state & top frames. */
export function describeThreadActivity(state: number, frames: DecodedFrame[]): string {
  const top = frames[0];
  const biz = frames.find((f) => f.category === 0);
  const topFn = top ? `${top.func}()` : '';
  const bizFn = biz ? `${biz.func}()` : topFn;

  if (state === 5) {
    if (frames.some((f) => f.file.includes('requests') || f.file.includes('urllib3'))) {
      return `事件循环阻塞：同步 HTTP 请求卡住主循环（${bizFn}）`;
    }
    if (frames.some((f) => f.file.includes('time.sleep') || f.func === 'sleep')) {
      return `事件循环阻塞：主线程执行同步 sleep（${bizFn}）`;
    }
    return `事件循环阻塞：主线程被同步操作卡住（${bizFn}）`;
  }
  if (state === 4) {
    return `疑似卡死：连续停留在 ${bizFn || topFn} 未推进`;
  }
  if (state === 2 || frames.some((f) => f.category === 4)) {
    return `锁竞争等待：阻塞在线程锁获取（${bizFn || topFn}）`;
  }
  if (state === 3) {
    if (frames.some((f) => f.file.includes('arbiter'))) return '主控进程轮询守护 Worker 心跳';
    if (frames.some((f) => f.file.includes('selectors') || f.file.includes('asyncio'))) {
      return '事件循环空闲，等待新请求到达';
    }
    return '线程池空闲待命，等待任务分发';
  }
  if (frames.some((f) => f.category === 2)) {
    return `数据库 IO 等待：执行 SQL 查询（${bizFn}）`;
  }
  if (frames.some((f) => f.category === 3)) {
    return `网络/外部 IO 等待：等待下游接口响应（${bizFn}）`;
  }
  if (biz) {
    return `CPU 执行业务逻辑：${biz.func}()`;
  }
  if (top) {
    return `框架调度处理：${top.subTag || top.func}()`;
  }
  return THREAD_STATE_LABELS[state] ?? '运行中';
}

/** Build the live concurrent Process -> Thread -> Call-Stack topology model for snapshot index. */
export function buildTopologyModel(
  payload: PyXrayReportPayload,
  snapshotIndex: number
): TopologyModel {
  const snap = payload.snapshots[snapshotIndex];
  const prevSnap = snapshotIndex > 0 ? payload.snapshots[snapshotIndex - 1] : null;
  if (!snap) {
    return { timestampMs: 0, elapsedMs: 0, processes: [] };
  }

  const memByPid = new Map<number, (NonNullable<PyXrayReportPayload['memory']>['processes'])[number]>();
  for (const mp of payload.memory?.processes ?? []) {
    memByPid.set(mp.pid, mp);
  }

  const processes: TopologyProcessNode[] = payload.processes.map((proc) => {
    const pm = snap.p[String(proc.pid)] ?? [0, 0, 0, 0, 0, 'S'];
    const memRow = memByPid.get(proc.pid);
    const rssMb = pm[1] ?? 0;
    const pssMb = pm[6] != null && pm[6] > 0 ? pm[6] : (memRow?.pssMb ?? rssMb);
    const ussMb = pm[7] != null && pm[7] > 0 ? pm[7] : (memRow?.ussMb ?? rssMb);

    const procThreads = payload.threads
      .filter((t) => t.pid === proc.pid)
      .map((th) => {
        const entry = snap.th[th.key];
        const state = entry ? entry[0] : 3;
        const frameIds = entry ? entry[1] : [];
        const domCat = entry ? entry[2] : 6;
        const decoded = frameIds.map((id) => decodeFrame(payload, id));

        const prevEntry = prevSnap?.th[th.key];
        const prevIds = new Set(prevEntry ? prevEntry[1] : []);

        // Detect self-looping (idle event loop / queue wait / repeated identical blocking stack)
        const sameTopAsPrev =
          !!prevEntry &&
          prevEntry[1]?.length > 0 &&
          frameIds.length > 0 &&
          prevEntry[1][0] === frameIds[0] &&
          prevEntry[0] === state;
        const isLooping = state === 3 || state === 4 || state === 5 || state === 2 || sameTopAsPrev;
        const loopLabel =
          state === 5
            ? '阻塞循环 ↻'
            : state === 4
              ? '持续卡住 ↻'
              : state === 2
                ? '锁自旋/等待 ↻'
                : state === 3
                  ? '事件等待 ↻'
                  : '持续执行 ↻';

        // Build top-down call chain (caller -> callee) up to 4 most meaningful nodes for the graph
        const callerToCallee = decoded.slice().reverse();
        const meaningful =
          state === 3
            ? callerToCallee.slice(-1)
            : callerToCallee.filter((f, idx, arr) => {
                // Keep entry framework, all business, IO, lock, and innermost leaf
                return (
                  f.category === 0 ||
                  f.category === 2 ||
                  f.category === 3 ||
                  f.category === 4 ||
                  idx === arr.length - 1 ||
                  (idx === 0 && f.category === 1)
                );
              });
        const compactChain = (meaningful.length > 0 ? meaningful : callerToCallee).slice(-4);
        const chain: TopologyStackStep[] = compactChain.map((frame, i) => ({
          frame,
          depth: i,
          changed: !!prevSnap && !prevIds.has(frame.id),
        }));

        const top = decoded[0];
        const shortFile = top ? top.file.split('/').slice(-2).join('/') : '';

        return {
          key: th.key,
          pid: th.pid,
          tid: th.tid,
          name: th.name,
          isMain: th.isMain,
          state,
          stateLabel: THREAD_STATE_LABELS[state] ?? '未知',
          dominantCat: domCat,
          whatDoing: describeThreadActivity(state, decoded),
          isLooping,
          loopLabel,
          topFunc: top ? `${top.func}()` : '空闲',
          topLocation: top ? `${shortFile}:${top.line}` : '',
          chain,
          totalFrames: decoded.length,
          allFrames: decoded,
        };
      });

    const hasCrit = procThreads.some((t) => t.state === 5 || t.state === 4 || t.state === 2);
    const hasIo = procThreads.some((t) => t.state === 1);
    const hasActive = procThreads.some((t) => t.state !== 3);
    const severity: TopologyProcessNode['severity'] = hasCrit
      ? 'critical'
      : hasIo
        ? 'warning'
        : hasActive
          ? 'active'
          : 'idle';

    const leadThread =
      procThreads.find((t) => t.state === 5 || t.state === 4 || t.state === 2) ??
      procThreads.find((t) => t.state !== 3) ??
      procThreads[0];

    return {
      pid: proc.pid,
      ppid: proc.ppid,
      role: proc.role,
      cmdline: proc.cmdline,
      cpuPct: pm[0] ?? 0,
      rssMb,
      pssMb,
      ussMb,
      numThreads: pm[2] ?? procThreads.length,
      openFds: pm[3] ?? 0,
      tcpConns: pm[4] ?? 0,
      memDeltaMb: memRow?.deltaMb ?? 0,
      memPatternCode: memRow?.patternCode ?? 'healthy',
      memPatternLabel: memRow?.patternLabel ?? '内存平稳',
      statusSummary: leadThread ? leadThread.whatDoing : '进程待命中',
      severity,
      threads: procThreads,
    };
  });

  return {
    timestampMs: snap.ts,
    elapsedMs: snap.t,
    processes,
  };
}
