import { useCallback, useEffect, useState } from 'react';
import { Download, Languages } from 'lucide-react';
import { ArchitectureCliView } from './components/ArchitectureCliView';
import { DiagnosisOverview } from './components/DiagnosisOverview';
import { FlamegraphView } from './components/FlamegraphView';
import { MemoryForensicsView } from './components/MemoryForensicsView';
import { ProcessStackTree } from './components/ProcessStackTree';
import { RuntimeTopologyGraph } from './components/RuntimeTopologyGraph';
import { ServiceDiscoveryView } from './components/ServiceDiscoveryView';
import { SwimlaneCanvas } from './components/SwimlaneCanvas';
import type {
  DiscoveredServiceItem,
  EnvCheckResult,
  PyXrayReportPayload,
  ReportListItem,
} from './types/pyxray';
import { useI18n } from './utils/I18nContext';
import { formatBytes } from './utils/replayEngine';

type TopSection = 'replay' | 'discovery' | 'cli';
type ReplaySubTab = 'timeline' | 'memory' | 'flamegraph';

export default function App() {
  const { lang, toggleLang, t } = useI18n();
  const [section, setSection] = useState<TopSection>('replay');
  const [subTab, setSubTab] = useState<ReplaySubTab>('timeline');

  const [reports, setReports] = useState<ReportListItem[]>([]);
  const [activeReportId, setActiveReportId] = useState<string>('fastapi_event_loop_demo');
  const [payload, setPayload] = useState<PyXrayReportPayload | null>(null);
  const [loadingReport, setLoadingReport] = useState<boolean>(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  // Playback state
  const [currentIndex, setCurrentIndex] = useState<number>(0);
  const [playing, setPlaying] = useState<boolean>(false);
  const [speed, setSpeed] = useState<number>(1);
  const [loop, setLoop] = useState<boolean>(true);

  // Tree filter & focused thread state
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [activeOnly, setActiveOnly] = useState<boolean>(false);
  const [businessOnly, setBusinessOnly] = useState<boolean>(false);
  const [selectedThreadKey, setSelectedThreadKey] = useState<string | null>(null);

  // Discovery & live target recording state
  const [services, setServices] = useState<DiscoveredServiceItem[]>([]);
  const [envCheck, setEnvCheck] = useState<EnvCheckResult | null>(null);
  const [loadingDiscovery, setLoadingDiscovery] = useState<boolean>(false);
  const [recordingKind, setRecordingKind] = useState<'fastapi' | 'django' | null>(null);
  const [recordError, setRecordError] = useState<string | null>(null);

  const fetchReportList = useCallback(async () => {
    try {
      const res = await fetch('/api/reports');
      if (!res.ok) return;
      const data = await res.json();
      setReports(data.reports ?? []);
    } catch {
      // handled by active report loader
    }
  }, []);

  const loadReport = useCallback(async (id: string) => {
    setLoadingReport(true);
    setLoadError(null);
    setPlaying(false);
    try {
      const res = await fetch(`/api/reports/${encodeURIComponent(id)}`);
      if (!res.ok) throw new Error('__LOADING_ERROR__');
      const data: PyXrayReportPayload = await res.json();
      setPayload(data);
      setActiveReportId(id);

      const interestingIdx = data.snapshots.findIndex((s) =>
        Object.values(s.th).some((entry) => entry[0] === 5 || entry[0] === 4 || entry[0] === 2)
      );
      const startIdx = interestingIdx >= 0 ? interestingIdx : 0;
      setCurrentIndex(startIdx);

      const firstFindingThread = data.diagnostics.findings.find((f) => f.affectedThread)?.affectedThread ?? null;
      setSelectedThreadKey(firstFindingThread);
    } catch (err) {
      setLoadError(err instanceof Error ? err.message : '__LOADING_ERROR__');
    } finally {
      setLoadingReport(false);
    }
  }, []);

  const refreshDiscovery = useCallback(async () => {
    setLoadingDiscovery(true);
    try {
      const [discRes, envRes] = await Promise.all([
        fetch('/api/discover'),
        fetch('/api/env-check'),
      ]);
      if (discRes.ok) {
        const d = await discRes.json();
        setServices(d.services ?? []);
      }
      if (envRes.ok) {
        setEnvCheck(await envRes.json());
      }
    } finally {
      setLoadingDiscovery(false);
    }
  }, []);

  useEffect(() => {
    fetchReportList();
    loadReport('fastapi_event_loop_demo');
    refreshDiscovery();
  }, [fetchReportList, loadReport, refreshDiscovery]);

  // Playback timer
  useEffect(() => {
    if (!playing || !payload || payload.snapshots.length === 0) return;
    const baseMs = Math.max(120, payload.meta.sampleIntervalMs || 500);
    const delay = Math.max(60, Math.round(baseMs / speed));
    const timer = window.setInterval(() => {
      setCurrentIndex((prev) => {
        if (prev + 1 < payload.snapshots.length) return prev + 1;
        if (loop) return 0;
        setPlaying(false);
        return prev;
      });
    }, delay);
    return () => window.clearInterval(timer);
  }, [playing, speed, loop, payload]);

  // Keyboard shortcuts for replay
  useEffect(() => {
    if (section !== 'replay' || subTab !== 'timeline' || !payload) return;
    const onKeyDown = (e: KeyboardEvent) => {
      const tag = (document.activeElement as HTMLElement | null)?.tagName;
      if (tag === 'INPUT' || tag === 'TEXTAREA') return;
      if (e.code === 'Space') {
        e.preventDefault();
        setPlaying((p) => !p);
      } else if (e.code === 'ArrowRight') {
        setPlaying(false);
        setCurrentIndex((i) => Math.min(payload.snapshots.length - 1, i + 1));
      } else if (e.code === 'ArrowLeft') {
        setPlaying(false);
        setCurrentIndex((i) => Math.max(0, i - 1));
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [section, subTab, payload]);

  const handleRunLiveTargetRecord = async (kind: 'fastapi' | 'django') => {
    setRecordingKind(kind);
    setRecordError(null);
    try {
      const res = await fetch('/api/targets/record', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ targetKind: kind, durationSec: 5 }),
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.error || '__LIVE_SAMPLE_FAILED__');
      }
      await fetchReportList();
      setPayload(data.payload);
      setActiveReportId(data.reportId);
      setCurrentIndex(0);
      setSelectedThreadKey(
        data.payload?.diagnostics?.findings?.find((f: { affectedThread: string | null }) => f.affectedThread)
          ?.affectedThread ?? null
      );
      setSection('replay');
      setSubTab('timeline');
    } catch (err) {
      setRecordError(err instanceof Error ? err.message : '__LIVE_SAMPLE_FAILED__');
    } finally {
      setRecordingKind(null);
    }
  };

  const handleExportHtml = () => {
    if (!activeReportId) return;
    const a = document.createElement('a');
    a.href = `/api/reports/${encodeURIComponent(activeReportId)}/html?download=1`;
    a.download = `pyxray_${activeReportId}.html`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
  };

  const handleJumpToThread = (threadKey: string) => {
    setSubTab('timeline');
    setSelectedThreadKey(threadKey);
    if (payload) {
      const hitIdx = payload.snapshots.findIndex((s) => {
        const entry = s.th[threadKey];
        return entry && entry[0] !== 3;
      });
      if (hitIdx >= 0) {
        setPlaying(false);
        setCurrentIndex(hitIdx);
      }
    }
  };

  const handleInspectFunction = (funcName: string) => {
    setSearchQuery(funcName);
    setSubTab('timeline');
  };

  return (
    <div className="min-h-screen bg-[#09090B] text-zinc-100">
      {/* Clean 3-Zone Top Bar Contract */}
      <header className="sticky top-0 z-30 border-b border-white/[0.07] bg-[#09090B]/90 backdrop-blur-md">
        <div className="max-w-[1440px] mx-auto px-6 h-14 flex items-center justify-between gap-8">
          <a
            href="#top"
            onClick={(e) => {
              e.preventDefault();
              setSection('replay');
            }}
            className="flex items-center gap-2.5 font-display text-lg font-bold tracking-tight text-zinc-50 whitespace-nowrap shrink-0"
          >
            <img
              src="/logo-mark.png"
              alt="pyxray logo"
              className="w-7 h-7 rounded-md shrink-0 ring-1 ring-white/10"
            />
            <span>pyxray</span>
          </a>

          <nav className="flex items-center gap-8 text-[13.5px] font-medium" aria-label={t('ariaMainNav')}>
            <button
              type="button"
              onClick={() => setSection('replay')}
              className={`py-4 -mb-px transition-colors whitespace-nowrap shrink-0 cursor-pointer border-b-2 ${
                section === 'replay'
                  ? 'border-zinc-100 text-zinc-50'
                  : 'border-transparent text-zinc-400 hover:text-zinc-200'
              }`}
            >
              {t('navReplay')}
            </button>
            <button
              type="button"
              onClick={() => setSection('discovery')}
              className={`py-4 -mb-px transition-colors whitespace-nowrap shrink-0 cursor-pointer border-b-2 ${
                section === 'discovery'
                  ? 'border-zinc-100 text-zinc-50'
                  : 'border-transparent text-zinc-400 hover:text-zinc-200'
              }`}
            >
              {t('navDiscovery')}
            </button>
            <button
              type="button"
              onClick={() => setSection('cli')}
              className={`py-4 -mb-px transition-colors whitespace-nowrap shrink-0 cursor-pointer border-b-2 ${
                section === 'cli'
                  ? 'border-zinc-100 text-zinc-50'
                  : 'border-transparent text-zinc-400 hover:text-zinc-200'
              }`}
            >
              {t('navCli')}
            </button>
          </nav>

          <div className="flex items-center gap-2 shrink-0">
            <button
              type="button"
              data-testid="lang-toggle"
              onClick={toggleLang}
              aria-label={t('langSwitchAria')}
              className="inline-flex items-center gap-1.5 rounded-lg border border-white/[0.1] bg-[#18181B] hover:bg-zinc-800 text-zinc-200 px-3 py-2 text-xs font-medium transition-colors whitespace-nowrap shrink-0 cursor-pointer"
            >
              <Languages className="w-3.5 h-3.5 text-zinc-400" />
              {t('langSwitchBtn')}
            </button>

            <button
              type="button"
              onClick={handleExportHtml}
              disabled={!payload}
              className="inline-flex items-center gap-1.5 rounded-lg bg-zinc-100 hover:bg-white disabled:opacity-50 text-zinc-950 px-3.5 py-2 text-xs font-semibold transition-colors whitespace-nowrap shrink-0 cursor-pointer"
            >
              <Download className="w-3.5 h-3.5" />
              {t('btnExportHtml')}
            </button>
          </div>
        </div>
      </header>

      <main id="top" className="max-w-[1440px] mx-auto px-6 py-6 space-y-5">
        {section === 'replay' && (
          <>
            {/* Workspace Control Strip: Report Switcher + View Mode */}
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div
                className="flex flex-wrap items-center gap-2"
                role="group"
                aria-label={t('ariaSelectReport')}
              >
                {reports.map((r) => {
                  const isActive = r.id === activeReportId;
                  return (
                    <button
                      key={r.id}
                      type="button"
                      onClick={() => loadReport(r.id)}
                      className={`px-3 py-1.5 rounded-lg border text-xs transition-colors whitespace-nowrap shrink-0 cursor-pointer ${
                        isActive
                          ? 'border-white/25 bg-[#18181B] text-zinc-50 font-semibold'
                          : 'border-white/[0.07] bg-[#111114] text-zinc-400 hover:border-white/15 hover:text-zinc-200'
                      }`}
                    >
                      {r.serviceName}
                      <span className="ml-2 font-mono text-[11px] text-zinc-500">
                        {r.durationSec}s · {formatBytes(r.htmlBytes)}
                      </span>
                    </button>
                  );
                })}
              </div>

              <div
                className="inline-flex items-center rounded-lg border border-white/[0.08] bg-[#111114] p-0.5 shrink-0"
                role="tablist"
                aria-label={t('ariaSwitchView')}
              >
                <button
                  type="button"
                  role="tab"
                  aria-selected={subTab === 'timeline'}
                  onClick={() => setSubTab('timeline')}
                  className={`px-3.5 py-1.5 rounded-md text-xs font-medium transition-colors whitespace-nowrap cursor-pointer ${
                    subTab === 'timeline'
                      ? 'bg-zinc-800 text-zinc-50'
                      : 'text-zinc-400 hover:text-zinc-200'
                  }`}
                >
                  {t('tabTimeline')}
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={subTab === 'memory'}
                  onClick={() => setSubTab('memory')}
                  className={`px-3.5 py-1.5 rounded-md text-xs font-medium transition-colors whitespace-nowrap cursor-pointer ${
                    subTab === 'memory'
                      ? 'bg-zinc-800 text-zinc-50'
                      : 'text-zinc-400 hover:text-zinc-200'
                  }`}
                >
                  {t('tabMemory')}
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={subTab === 'flamegraph'}
                  onClick={() => setSubTab('flamegraph')}
                  className={`px-3.5 py-1.5 rounded-md text-xs font-medium transition-colors whitespace-nowrap cursor-pointer ${
                    subTab === 'flamegraph'
                      ? 'bg-zinc-800 text-zinc-50'
                      : 'text-zinc-400 hover:text-zinc-200'
                  }`}
                >
                  {t('tabFlame', { sec: payload?.meta.durationSec ?? 60 })}
                </button>
              </div>
            </div>

            {loadingReport && (
              <div className="surface-card rounded-xl p-8 space-y-4">
                <div className="h-5 w-72 bg-zinc-800/80 rounded" />
                <div className="h-3.5 w-full bg-zinc-900 rounded" />
                <div className="h-48 w-full bg-zinc-900/70 rounded-lg" />
              </div>
            )}

            {loadError && !loadingReport && (
              <div
                className="rounded-xl border border-rose-500/30 bg-[#111114] p-6 text-sm text-rose-300"
                role="alert"
              >
                {loadError === '__LOADING_ERROR__' ? t('loadingError') : loadError}
              </div>
            )}

            {payload && !loadingReport && (
              <>
                <DiagnosisOverview
                  meta={payload.meta}
                  diagnostics={payload.diagnostics}
                  memorySummary={payload.memory?.summary}
                  onJumpToThread={handleJumpToThread}
                  onOpenMemory={() => setSubTab('memory')}
                />

                {subTab === 'timeline' ? (
                  <div className="space-y-5">
                    <SwimlaneCanvas
                      payload={payload}
                      currentIndex={currentIndex}
                      selectedThreadKey={selectedThreadKey}
                      playing={playing}
                      speed={speed}
                      loop={loop}
                      onIndexChange={(idx) => {
                        setPlaying(false);
                        setCurrentIndex(idx);
                      }}
                      onSelectThread={setSelectedThreadKey}
                      onTogglePlay={() => setPlaying((p) => !p)}
                      onStepPrev={() => {
                        setPlaying(false);
                        setCurrentIndex((i) => Math.max(0, i - 1));
                      }}
                      onStepNext={() => {
                        setPlaying(false);
                        setCurrentIndex((i) => Math.min(payload.snapshots.length - 1, i + 1));
                      }}
                      onSpeedChange={setSpeed}
                      onToggleLoop={() => setLoop((l) => !l)}
                    />

                    <RuntimeTopologyGraph
                      payload={payload}
                      currentIndex={currentIndex}
                      selectedThreadKey={selectedThreadKey}
                      onSelectThread={setSelectedThreadKey}
                      onOpenMemory={() => setSubTab('memory')}
                    />

                    <ProcessStackTree
                      payload={payload}
                      currentIndex={currentIndex}
                      searchQuery={searchQuery}
                      activeOnly={activeOnly}
                      businessOnly={businessOnly}
                      selectedThreadKey={selectedThreadKey}
                      onSelectThread={setSelectedThreadKey}
                      onSearchChange={setSearchQuery}
                      onActiveOnlyChange={setActiveOnly}
                      onBusinessOnlyChange={setBusinessOnly}
                    />
                  </div>
                ) : subTab === 'memory' ? (
                  <MemoryForensicsView
                    memory={payload.memory}
                    durationSec={payload.meta.durationSec}
                    onJumpToSnapshot={(snapIdx) => {
                      setPlaying(false);
                      setCurrentIndex(snapIdx);
                      setSubTab('timeline');
                    }}
                  />
                ) : (
                  <FlamegraphView
                    payload={payload}
                    onInspectFunction={handleInspectFunction}
                  />
                )}
              </>
            )}
          </>
        )}

        {section === 'discovery' && (
          <ServiceDiscoveryView
            services={services}
            envCheck={envCheck}
            loadingDiscovery={loadingDiscovery}
            recordingKind={recordingKind}
            recordError={recordError === '__LIVE_SAMPLE_FAILED__' ? t('liveSampleFailed') : recordError}
            onRefreshDiscovery={refreshDiscovery}
            onRunLiveTargetRecord={handleRunLiveTargetRecord}
          />
        )}

        {section === 'cli' && <ArchitectureCliView />}
      </main>
    </div>
  );
}
