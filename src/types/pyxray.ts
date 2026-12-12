export interface CompressionStats {
  rawFrameRefs: number;
  uniqueFrames: number;
  uniqueStrings: number;
  compressionRatio: number;
}

export interface ReportMeta {
  serviceName: string;
  discoveryMode: string;
  framework: string;
  serverType: string;
  hostname: string;
  pythonVersion: string;
  startTimeMs: number;
  endTimeMs: number;
  durationSec: number;
  sampleIntervalMs: number;
  totalSnapshots: number;
  processCount: number;
  totalThreadCount: number;
  samplerBackend: string;
  compressionStats: CompressionStats;
  demo?: boolean;
  platform?: string;
  redacted?: boolean;
  quality?: { dropped: number; partial: number; stackSamples: number };
  capabilities?: Record<string, boolean>;
}

export interface ProcessNode {
  pid: number;
  ppid: number;
  role: 'Master' | 'Worker' | 'Subprocess' | string;
  name: string;
  cmdline: string;
  framework: string;
}

export interface ThreadNode {
  key: string;
  pid: number;
  tid: number;
  name: string;
  isMain: boolean;
}

/** [cpuPct, rssMb, numThreads, openFds, tcpConns, statusCode, pssMb?, ussMb?] */
export type CompactProcessMetrics = [
  number | null,
  number,
  number,
  number | null,
  number | null,
  string,
  (number | null)?,
  (number | null)?,
  (number | null)?,
];

/** [stateCode, frameIds[], dominantCategoryCode] */
export type CompactThreadEntry = [number, number[], number];

export interface CompactSnapshot {
  t: number;
  ts: number;
  sources?: Record<string, string>;
  quality?: { elapsedMs: number; dropped: number; errors: string[] };
  p: Record<string, CompactProcessMetrics>;
  th: Record<string, CompactThreadEntry>;
}

export type BilingualFields = Partial<Record<'en' | 'zh', Record<string, string>>>;

export interface DiagnosticFinding {
  id: string;
  severity: 'critical' | 'warning' | 'info';
  category: string;
  title: string;
  detail: string;
  suggestion: string;
  evidence?: {
    start: number;
    end: number;
    index: number;
    frameId?: number;
    intervals?: number[][];
    kind: string;
  };
  affectedPid: number | null;
  affectedThread: string | null;
  ratioPct: number;
  sampleFrame: string;
  i18n?: BilingualFields;
}

export interface HotspotItem {
  frameId: number;
  file: string;
  func: string;
  line: number;
  category: string;
  subTag: string;
  selfSamples: number;
  totalSamples: number;
  pct: number;
}

export interface DiagnosticSummary {
  healthLevel: 'healthy' | 'warning' | 'critical' | 'unknown';
  summaryHeadline: string;
  plainSummary: string;
  findings: DiagnosticFinding[];
  hotspots: HotspotItem[];
  i18n?: BilingualFields;
}

export interface ProcessMemoryRow {
  pid: number;
  rssMb: number;
  pssMb: number | null;
  ussMb: number | null;
  regions?: [string, string, number, number][];
  regionIndex?: number;
  sharedMb: number | null;
  deltaMb: number;
  peakIndex?: number;
  peakRssMb: number;
  patternCode: string;
  patternLabel?: string;
  i18n?: BilingualFields;
}
export interface MemoryProfile {
  summary: { sharingHypothesis?: boolean; windowDeltaMb: number | null };
  processes: ProcessMemoryRow[];
  timeline: {
    snapIdx: number;
    t: number;
    rssMb: number | null;
    pssMb: number | null;
    ussMb: number | null;
    byPid: Record<string, number>;
  }[];
}

export interface PyXrayReportPayload {
  schemaVersion: string;
  sources?: Record<string, string>;
  meta: ReportMeta;
  strings: string[];
  /** [fileIdx, funcIdx, line, categoryCode, subTagIdx] */
  frames: [number, number, number, number, number][];
  processes: ProcessNode[];
  threads: ThreadNode[];
  snapshots: CompactSnapshot[];
  diagnostics: DiagnosticSummary;
  memory?: MemoryProfile;
}

export interface ReportListItem {
  id: string;
  meta: ReportMeta;
  health: DiagnosticSummary['healthLevel'];
  size: number;
  mtime: number;
}

export interface DiscoveredServiceItem {
  source: string;
  serviceName: string;
  mainPid: number;
  childCount: number;
  totalProcesses: number;
  framework: string;
  serverType: string;
  cmdline: string;
  pids: number[];
  created?: number;
}

export interface EnvCheckResult {
  pyspyPath: string | null;
  hasPsutil: boolean;
  platform: string;
  roots: string[];
  readyForPyspy: boolean;
  hasCapSysPtrace?: boolean;
  ptraceScope?: number;
}

export interface Session {
  id: string;
  pid: number;
  running: boolean;
  remaining: number | null;
  saving: boolean;
  error: string | null;
  reportId: string | null;
}

export interface DecodedFrame {
  id: number;
  file: string;
  func: string;
  line: number;
  category: number;
  subTag: string;
}

export interface FlameCell {
  key: string;
  name: string;
  func: string;
  file: string;
  line: number;
  category: number;
  value: number;
  depth: number;
  xPct: number;
  wPct: number;
}
