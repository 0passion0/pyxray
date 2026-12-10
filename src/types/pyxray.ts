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
  number,
  number,
  number,
  number,
  number,
  string,
  number?,
  number?,
];

/** [stateCode, frameIds[], dominantCategoryCode] */
export type CompactThreadEntry = [number, number[], number];

export interface CompactSnapshot {
  t: number;
  ts: number;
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
  healthLevel: 'healthy' | 'warning' | 'critical';
  summaryHeadline: string;
  plainSummary: string;
  findings: DiagnosticFinding[];
  hotspots: HotspotItem[];
  i18n?: BilingualFields;
}

export interface MemorySummary {
  totalRssMb: number;
  realPssMb: number;
  totalUssMb: number;
  sharedCowSavedMb: number;
  rssInflationPct: number;
  anonMb: number;
  fileBackedMb: number;
  swapMb: number;
  windowDeltaMb: number;
  growthRateMbPerMin: number;
  cowEfficiencyPct: number;
  duplicateWasteMb: number;
  accumulationMb: number;
  dominantPattern: string;
  verdictHeadline: string;
  verdictDetail: string;
  dataSource: string;
  i18n?: BilingualFields;
}

export interface ProcessMemoryRow {
  pid: number;
  role: string;
  cmdline: string;
  rssMb: number;
  pssMb: number;
  ussMb: number;
  sharedMb: number;
  privateDirtyMb: number;
  anonMb: number;
  fileBackedMb: number;
  swapMb: number;
  startRssMb: number;
  endRssMb: number;
  peakRssMb: number;
  deltaMb: number;
  growthRateMbPerMin: number;
  cowRatioPct: number;
  openFds: number;
  tcpConns: number;
  numThreads: number;
  patternCode: string;
  patternLabel: string;
  i18n?: BilingualFields;
}

export interface MemoryCategoryItem {
  name: string;
  sizeMb: number;
  pct: number;
  patternCode: string;
  color: string;
  description: string;
  i18n?: BilingualFields;
}

export interface MemoryConsumerItem {
  id: string;
  name: string;
  location: string;
  owner: string;
  sizeMb: number;
  deltaMb: number;
  pct: number;
  patternCode: string;
  patternLabel: string;
  evidence: string;
  suggestion: string;
  i18n?: BilingualFields;
}

export interface MemoryTimelinePoint {
  snapIdx: number;
  t: number;
  rssMb: number;
  pssMb: number;
  ussMb: number;
  byPid: Record<string, number>;
}

export interface MemoryProfile {
  summary: MemorySummary;
  processes: ProcessMemoryRow[];
  categories: MemoryCategoryItem[];
  consumers: MemoryConsumerItem[];
  timeline: MemoryTimelinePoint[];
}

export interface PyXrayReportPayload {
  schemaVersion: string;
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
  serviceName: string;
  framework: string;
  discoveryMode: string;
  durationSec: number;
  totalSnapshots: number;
  processCount: number;
  healthLevel: 'healthy' | 'warning' | 'critical';
  htmlBytes: number;
  isLiveCapture: boolean;
  mtimeMs: number;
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
}

export interface EnvIssueItem {
  code: string;
  severity: 'error' | 'warning';
  title: string;
  explanation: string;
  fixCommand: string;
  i18n?: BilingualFields;
}

export interface EnvCheckResult {
  pyspyPath: string | null;
  hasPsutil: boolean;
  hasRich: boolean;
  hasTyper: boolean;
  isRoot: boolean;
  hasCapSysPtrace: boolean;
  ptraceScope: number | null;
  readyForPyspy: boolean;
  issues: EnvIssueItem[];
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
