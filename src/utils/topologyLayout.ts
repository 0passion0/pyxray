import type { DecodedFrame, PyXrayReportPayload } from '../types/pyxray';
import { type Lang, pickText, t, tLoopLabel, tMemPattern, tStateLabel, tSubTag } from './i18n';
import { decodeFrame, filterAppFocusedChain, pickPrimaryUserFrame } from './replayEngine';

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
  hiddenLibFrames: number;
  totalFrames: number;
  allFrames: DecodedFrame[];
}

export interface TopologyProcessNode {
  pid: number;
  ppid: number;
  role: string;
  cmdline: string;
  cpuPct: number | null;
  rssMb: number;
  pssMb: number | null;
  ussMb: number | null;
  numThreads: number;
  openFds: number | null;
  tcpConns: number | null;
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

/** Generate a clear plain-language live activity narration from thread state & top frames. */
export function describeThreadActivity(state: number, frames: DecodedFrame[], lang: Lang = 'en'): string {
  if (state === 6 || !frames.length) return tStateLabel(lang, state);
  const top = frames[0];
  const biz = frames.find((f) => f.category === 0);
  const topFn = top ? `${top.func}()` : '';
  const bizFn = biz ? `${biz.func}()` : topFn;

  if (state === 5) {
    if (frames.some((f) => f.file.includes('requests') || f.file.includes('urllib3'))) {
      return t(lang, 'eventLoopSyncHttp', { target: bizFn });
    }
    if (frames.some((f) => f.file.includes('time.sleep') || f.func === 'sleep')) {
      return t(lang, 'eventLoopSyncSleep', { target: bizFn });
    }
    return t(lang, 'eventLoopSyncGeneric', { target: bizFn });
  }
  if (state === 4) {
    return t(lang, 'suspectedStuck', { target: bizFn || topFn });
  }
  if (state === 2 || frames.some((f) => f.category === 4)) {
    return t(lang, 'lockWait', { target: bizFn || topFn });
  }
  if (state === 3) {
    if (frames.some((f) => f.file.includes('arbiter'))) return t(lang, 'masterPoll');
    if (frames.some((f) => f.file.includes('selectors') || f.file.includes('asyncio'))) {
      return t(lang, 'eventLoopWait');
    }
    return t(lang, 'poolIdle');
  }
  if (frames.some((f) => f.category === 2)) {
    return t(lang, 'dbIoWait', { target: bizFn });
  }
  if (frames.some((f) => f.category === 3)) {
    return t(lang, 'netIoWait', { target: bizFn });
  }
  if (biz) {
    return t(lang, 'cpuBizExec', { target: `${biz.func}()` });
  }
  if (top) {
    const tag = tSubTag(lang, top.subTag) || top.func;
    return t(lang, 'fwDispatch', { target: `${tag}()` });
  }
  return tStateLabel(lang, state) || t(lang, 'runningFallback');
}

/** Build the live concurrent Process -> Thread -> Call-Stack topology model for snapshot index. */
export function buildTopologyModel(
  payload: PyXrayReportPayload,
  snapshotIndex: number,
  lang: Lang = 'en',
  showSystemLibs: boolean = false,
): TopologyModel {
  const snap = payload.snapshots[snapshotIndex];
  const prevSnap = snapshotIndex > 0 ? payload.snapshots[snapshotIndex - 1] : null;
  if (!snap) {
    return { timestampMs: 0, elapsedMs: 0, processes: [] };
  }

  const memByPid = new Map<number, NonNullable<PyXrayReportPayload['memory']>['processes'][number]>();
  for (const mp of payload.memory?.processes ?? []) {
    memByPid.set(mp.pid, mp);
  }

  const processes: TopologyProcessNode[] = payload.processes
    .filter((p) => snap.p[String(p.pid)])
    .map((proc) => {
      const pm = snap.p[String(proc.pid)] ?? [0, 0, 0, 0, 0, 'S'];
      const memRow = memByPid.get(proc.pid);
      const rssMb = pm[1] ?? 0;
      const pssMb = pm[6] ?? null;
      const ussMb = pm[7] ?? null;

      const procThreads = payload.threads
        .filter((th) => th.pid === proc.pid && snap.th[th.key])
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
          const loopLabel = tLoopLabel(lang, state);

          // Build top-down call chain (caller -> callee): prioritize user business code + direct cause leaf,
          // collapsing redundant Python system/pip/framework boilerplate unless showSystemLibs is enabled.
          const callerToCallee = decoded.slice().reverse();
          let selectedFrames: DecodedFrame[];
          let hiddenLibFrames = 0;

          if (state === 3) {
            selectedFrames = callerToCallee.slice(-1);
            hiddenLibFrames = Math.max(0, callerToCallee.length - selectedFrames.length);
          } else if (showSystemLibs) {
            selectedFrames = callerToCallee.slice(-6);
            hiddenLibFrames = Math.max(0, callerToCallee.length - selectedFrames.length);
          } else {
            const filtered = filterAppFocusedChain(callerToCallee, false);
            selectedFrames = filtered.frames.slice(-4);
            hiddenLibFrames = Math.max(0, callerToCallee.length - selectedFrames.length);
          }

          const chain: TopologyStackStep[] = selectedFrames.map((frame, i) => ({
            frame,
            depth: i,
            changed: !!prevSnap && !prevIds.has(frame.id),
          }));

          const primary = pickPrimaryUserFrame(decoded);
          const shortFile = primary ? primary.file.split('/').slice(-2).join('/') : '';

          return {
            key: th.key,
            pid: th.pid,
            tid: th.tid,
            name: th.name,
            isMain: th.isMain,
            state,
            stateLabel: tStateLabel(lang, state),
            dominantCat: domCat,
            whatDoing: describeThreadActivity(state, decoded, lang),
            isLooping,
            loopLabel,
            topFunc: primary ? `${primary.func}()` : tStateLabel(lang, state),
            topLocation: primary ? `${shortFile}:${primary.line}` : '',
            chain,
            hiddenLibFrames,
            totalFrames: decoded.length,
            allFrames: decoded,
          };
        });

      const hasCrit = procThreads.some((th) => th.state === 5 || th.state === 4 || th.state === 2);
      const hasIo = procThreads.some((th) => th.state === 1);
      const hasActive = procThreads.some((th) => th.state !== 3 && th.state !== 6);
      const severity: TopologyProcessNode['severity'] = hasCrit
        ? 'critical'
        : hasIo
          ? 'warning'
          : hasActive
            ? 'active'
            : 'idle';

      const leadThread =
        procThreads.find((th) => th.state === 5 || th.state === 4 || th.state === 2) ??
        procThreads.find((th) => th.state !== 3) ??
        procThreads[0];

      const memPatternCode = memRow?.patternCode ?? 'healthy';
      const memPatternLabel = memRow
        ? pickText(lang, memRow, 'patternLabel', tMemPattern(lang, memPatternCode))
        : tMemPattern(lang, 'healthy');

      return {
        pid: proc.pid,
        ppid: proc.ppid,
        role: proc.role,
        cmdline: proc.cmdline,
        cpuPct: pm[0] ?? null,
        rssMb,
        pssMb,
        ussMb,
        numThreads: pm[2] ?? procThreads.length,
        openFds: pm[3],
        tcpConns: pm[4],
        memDeltaMb: memRow?.deltaMb ?? 0,
        memPatternCode,
        memPatternLabel,
        statusSummary: leadThread ? leadThread.whatDoing : t(lang, 'procIdleSummary'),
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
