import type {
  CompactSnapshot,
  DecodedFrame,
  FlameCell,
  ProcessNode,
  PyXrayReportPayload,
  ThreadNode,
} from '../types/pyxray';
import { type Lang, t, tStateLabel, tSubTag } from './i18n';

export const THREAD_STATE_LABELS: Record<number, string> = {
  0: 'CPU Running',
  1: 'IO Wait',
  2: 'Lock Wait',
  3: 'Idle',
  4: 'Suspected Stuck',
  5: 'Event Loop Blocked',
  6: 'Unknown',
};

export function getThreadStateLabel(stateCode: number, lang: Lang = 'en'): string {
  return tStateLabel(lang, stateCode);
}

export const CATEGORY_COLORS: Record<number, string> = {
  0: '#10B981', // Business code (Emerald)
  1: '#60A5FA', // Framework (Cobalt)
  2: '#F59E0B', // DB IO (Amber)
  3: '#F59E0B', // Net IO (Amber)
  4: '#F43F5E', // Lock / Blocking (Rose)
  5: '#52525B', // Stdlib / Third-party (Zinc)
  6: '#27272A', // Idle (Graphite)
};

const decodedCache = new WeakMap<PyXrayReportPayload, Map<number, DecodedFrame>>();
export function decodeFrame(payload: PyXrayReportPayload, frameId: number): DecodedFrame {
  let cache = decodedCache.get(payload);
  if (!cache) {
    cache = new Map();
    decodedCache.set(payload, cache);
  }
  const hit = cache.get(frameId);
  if (hit) return hit;
  const tuple = payload.frames[frameId];
  if (!tuple) {
    return { id: frameId, file: '', func: '<unknown>', line: 0, category: 5, subTag: '' };
  }
  const frame = {
    id: frameId,
    file: payload.strings[tuple[0]] ?? '',
    func: payload.strings[tuple[1]] ?? '',
    line: tuple[2] ?? 0,
    category: tuple[3] ?? 5,
    subTag: payload.strings[tuple[4]] ?? '',
  };
  cache.set(frameId, frame);
  return frame;
}

/** True for redundant Python stdlib, pip package, framework wrapper, or idle frames. */
export function isSystemOrPipFrame(frame: DecodedFrame): boolean {
  if (frame.category === 0) return false;
  if (frame.category === 2 || frame.category === 3 || frame.category === 4) return false;
  return true;
}

/** Pick the most informative frame for a developer: user's own business code first, then direct IO/Lock cause, then raw top frame. */
export function pickPrimaryUserFrame(frames: DecodedFrame[]): DecodedFrame | null {
  for (const f of frames) {
    if (f.category === 0) return f;
  }
  for (const f of frames) {
    if (f.category === 4 || f.category === 2 || f.category === 3) return f;
  }
  return frames[0] ?? null;
}

/**
 * Given a caller -> callee frame sequence, prioritize user business code and at most
 * the innermost direct blocking/IO/Lock leaf, collapsing redundant Python/pip/framework frames.
 */
export function filterAppFocusedChain(
  callerToCallee: DecodedFrame[],
  includeSystemLibs: boolean,
): { frames: DecodedFrame[]; hiddenLibCount: number } {
  if (includeSystemLibs || callerToCallee.length === 0) {
    return { frames: callerToCallee, hiddenLibCount: 0 };
  }
  const bizFrames = callerToCallee.filter((f) => f.category === 0);
  // Innermost direct blocking / IO / lock leaf (closest to actual stall point)
  let causeLeaf: DecodedFrame | null = null;
  for (let i = callerToCallee.length - 1; i >= 0; i--) {
    const c = callerToCallee[i].category;
    if (c === 4 || c === 2 || c === 3) {
      causeLeaf = callerToCallee[i];
      break;
    }
  }

  let kept: DecodedFrame[];
  if (bizFrames.length > 0) {
    kept = causeLeaf ? [...bizFrames, causeLeaf] : bizFrames;
  } else if (causeLeaf) {
    kept = [causeLeaf];
  } else {
    kept = callerToCallee.slice(-1);
  }
  return {
    frames: kept,
    hiddenLibCount: Math.max(0, callerToCallee.length - kept.length),
  };
}

export function getSwimlaneCellColor(stateCode: number, dominantCategory: number): string {
  if (stateCode === 6) return '#444c59';
  if (stateCode === 2 || stateCode === 4 || stateCode === 5) {
    return '#F43F5E';
  }
  if (stateCode === 3) {
    return '#232329';
  }
  return CATEGORY_COLORS[dominantCategory] ?? '#3F3F46';
}

export function getChangedFrameIds(
  prevSnap: CompactSnapshot | null,
  currSnap: CompactSnapshot | null,
  threadKey: string,
): Set<number> {
  const changed = new Set<number>();
  if (!prevSnap || !currSnap) return changed;
  const currEntry = currSnap.th[threadKey];
  if (!currEntry) return changed;
  const prevIds = new Set(prevSnap.th[threadKey]?.[1] ?? []);
  for (const fid of currEntry[1]) {
    if (!prevIds.has(fid)) {
      changed.add(fid);
    }
  }
  return changed;
}

export interface TreeFilterOptions {
  searchQuery: string;
  activeOnly: boolean;
  businessOnly: boolean;
}

export interface FilteredThreadView {
  thread: ThreadNode;
  stateCode: number;
  stateLabel: string;
  dominantCategory: number;
  frames: DecodedFrame[];
  changedFrameIds: Set<number>;
}

export interface FilteredProcessView {
  process: ProcessNode;
  cpuPct: number | null;
  rssMb: number;
  numThreads: number;
  openFds: number | null;
  tcpConns: number | null;
  status: string;
  threads: FilteredThreadView[];
}

export function filterProcessTree(
  payload: PyXrayReportPayload,
  snapshotIndex: number,
  options: TreeFilterOptions,
  lang: Lang = 'en',
): FilteredProcessView[] {
  const snap = payload.snapshots[snapshotIndex];
  if (!snap) return [];
  const prevSnap = snapshotIndex > 0 ? payload.snapshots[snapshotIndex - 1] : null;
  const q = options.searchQuery.trim().toLowerCase();

  const result: FilteredProcessView[] = [];
  for (const proc of payload.processes) {
    const metrics = snap.p[String(proc.pid)] ?? [0, 0, 0, 0, 0, 'S'];
    const procThreads = payload.threads.filter((th) => th.pid === proc.pid);
    const matchedThreads: FilteredThreadView[] = [];

    for (const th of procThreads) {
      const entry = snap.th[th.key];
      if (!entry) continue;
      const [stateCode, frameIds, dominantCategory] = entry;
      if (options.activeOnly && stateCode === 3) continue;

      const decoded = frameIds.map((fid) => decodeFrame(payload, fid));
      if (q) {
        const hit =
          th.name.toLowerCase().includes(q) ||
          proc.name.toLowerCase().includes(q) ||
          String(proc.pid).includes(q) ||
          decoded.some(
            (f) =>
              f.file.toLowerCase().includes(q) ||
              f.func.toLowerCase().includes(q) ||
              f.subTag.toLowerCase().includes(q) ||
              tSubTag(lang, f.subTag).toLowerCase().includes(q),
          );
        if (!hit) continue;
      }

      const displayFrames = options.businessOnly ? decoded.filter((f) => f.category === 0) : decoded;

      matchedThreads.push({
        thread: th,
        stateCode,
        stateLabel: getThreadStateLabel(stateCode, lang),
        dominantCategory,
        frames: displayFrames,
        changedFrameIds: getChangedFrameIds(prevSnap, snap, th.key),
      });
    }

    if (matchedThreads.length > 0) {
      result.push({
        process: proc,
        cpuPct: metrics[0],
        rssMb: metrics[1],
        numThreads: metrics[2],
        openFds: metrics[3],
        tcpConns: metrics[4],
        status: metrics[5],
        threads: matchedThreads,
      });
    }
  }
  return result;
}

interface InternalFlameNode {
  name: string;
  func: string;
  file: string;
  line: number;
  category: number;
  value: number;
  children: Map<string, InternalFlameNode>;
}

export function buildFlamegraphCells(
  payload: PyXrayReportPayload,
  rootFilter = '',
  lang: Lang = 'en',
  hideSystemLibs = true,
): { cells: FlameCell[]; maxDepth: number; totalSamples: number } {
  const root: InternalFlameNode = {
    name: t(lang, 'rootCellTitle', { sec: payload.meta.durationSec }),
    func: '',
    file: '',
    line: 0,
    category: 1,
    value: 0,
    children: new Map(),
  };

  const filterLow = rootFilter.trim().toLowerCase();

  for (const snap of payload.snapshots) {
    for (const entry of Object.values(snap.th)) {
      const [stateCode, frameIds] = entry;
      if (stateCode === 3 || frameIds.length === 0) continue;
      const rawOrdered = [...frameIds].reverse().map((fid) => decodeFrame(payload, fid));
      const ordered = hideSystemLibs ? filterAppFocusedChain(rawOrdered, false).frames : rawOrdered;
      if (ordered.length === 0) continue;
      if (filterLow) {
        const hit = ordered.some(
          (f) => f.func.toLowerCase().includes(filterLow) || f.file.toLowerCase().includes(filterLow),
        );
        if (!hit) continue;
      }

      root.value += 1;
      let cursor = root;
      for (const fr of ordered) {
        const shortFile = fr.file.split('/').pop() || fr.file;
        const label = `${fr.func} (${shortFile}:${fr.line})`;
        let child = cursor.children.get(String(fr.id));
        if (!child) {
          child = {
            name: label,
            func: fr.func,
            file: fr.file,
            line: fr.line,
            category: fr.category,
            value: 0,
            children: new Map(),
          };
          cursor.children.set(String(fr.id), child);
        }
        child.value += 1;
        cursor = child;
      }
    }
  }

  const cells: FlameCell[] = [];
  let maxDepth = 0;

  function walk(node: InternalFlameNode, depth: number, xPct: number, wPct: number, pathKey: string) {
    if (depth > maxDepth) maxDepth = depth;
    cells.push({
      key: `${depth}:${pathKey}`,
      name: node.name,
      func: node.func,
      file: node.file,
      line: node.line,
      category: node.category,
      value: node.value,
      depth,
      xPct,
      wPct,
    });
    const sortedKids = Array.from(node.children.values()).sort((a, b) => b.value - a.value);
    let offset = xPct;
    for (const [childIndex, child] of sortedKids.entries()) {
      const cw = node.value > 0 ? (child.value / node.value) * wPct : 0;
      if (cw >= 0.4) {
        walk(child, depth + 1, offset, cw, `${pathKey}/${childIndex}`);
      }
      offset += cw;
    }
  }

  if (root.value > 0) {
    walk(root, 0, 0, 100, 'root');
  }

  return { cells, maxDepth, totalSamples: root.value };
}

export function formatSec(ms: number): string {
  return `${(ms / 1000).toFixed(1)}s`;
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  return `${(bytes / 1024).toFixed(1)} KB`;
}
