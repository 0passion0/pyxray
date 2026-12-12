import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import {
  Activity,
  AlignLeft,
  ChevronDown,
  ChevronRight,
  Columns2,
  Cpu,
  Flame,
  GitFork,
  Layers3,
  ListFilter,
  Maximize,
  MemoryStick,
  Minimize,
  Network,
  PanelLeft,
  PanelRight,
  Search,
  TriangleAlert,
} from 'lucide-react';
import type { DiagnosticFinding as Finding, PyXrayReportPayload as Report } from '../types/pyxray';
import {
  decodeFrame,
  getSwimlaneCellColor,
  pickPrimaryUserFrame,
  CATEGORY_COLORS,
} from '../utils/replayEngine';
import { remember, stored, useText, clamp, seconds, metric } from '../utils/studio';
import { useI18n } from '../utils/I18nContext';
import { tStateLabel, tSubTag } from '../utils/i18n';
import { Timeline } from './Timeline';
import { RuntimeTopologyGraph } from './RuntimeTopologyGraph';
import { FlamegraphView } from './FlamegraphView';
import { SourcePanel } from './SourcePanel';
import { MemoryPanel } from './MemoryPanel';

type Props = { report: Report; live?: boolean; actions?: ReactNode };
export function Workspace({ report, live = false, actions }: Props) {
  const { lang, pick } = useI18n(),
    t = useText();
  const [paused, setPaused] = useState<Report | null>(null);
  const data = paused ?? report;
  const { meta, snapshots, diagnostics } = data;
  const findings = diagnostics.findings.filter((f) => f.category !== 'healthy');
  const first = findings[0];
  const [position, setPosition] = useState(first?.evidence?.index ?? 0);
  const [key, setKey] = useState(first?.affectedThread ?? '');
  const [fid, setFid] = useState<number | undefined>(first?.evidence?.frameId);
  const [tab, setTab] = useState('stack'),
    [filter, setFilter] = useState(''),
    [severity, setSeverity] = useState('');
  const [collapsed, setCollapsed] = useState<number[]>([]);
  const [playing, setPlaying] = useState(false),
    [range, setRange] = useState<[number, number] | null>(null);
  const [layout, setLayout] = useState(() =>
    stored('layout', { left: 226, right: 360, hideLeft: false, hideRight: false }),
  );
  const [full, setFull] = useState(false),
    [drawer, setDrawer] = useState('');
  const [business, setBusiness] = useState(false),
    [search, setSearch] = useState('');
  const [alertId, setAlertId] = useState(first?.id);
  const wasLive = useRef(live);
  const following = live && !paused;
  useEffect(() => {
    if (wasLive.current && !live && !paused) setPosition(snapshots.length - 1);
    wasLive.current = live;
  }, [live, paused, snapshots.length]);
  const index = following ? snapshots.length - 1 : clamp(position, 0, snapshots.length - 1);
  const snap = snapshots[index];
  const groups = useMemo(() => {
    const index = new Map<number, typeof data.threads>();
    for (const th of data.threads) {
      if (!index.has(th.pid)) index.set(th.pid, []);
      index.get(th.pid)!.push(th);
    }
    return data.processes.map((p) => ({ p, threads: index.get(p.pid) ?? [] }));
  }, [data]);
  const all = snap.th;
  const thread = all[key]
    ? key
    : (Object.keys(all).find((k) => all[k][1].length && all[k][0] !== 3) ?? Object.keys(all)[0] ?? '');
  const row = data.threads.find((th) => th.key === thread);
  const entry = all[thread];
  const previous = new Set(snapshots[index - 1]?.th[thread]?.[1] ?? []);
  const frames = (entry?.[1] ?? []).map((id) => decodeFrame(data, id));
  const selected = frames.find((f) => f.id === fid) ?? pickPrimaryUserFrame(frames);
  const process = data.processes.find((p) => p.pid === row?.pid);
  const metrics = Object.values(snap.p);
  const total = (k: 0 | 1 | 2 | 3 | 4) =>
    metrics.length && metrics.every((m) => m[k] != null)
      ? metrics.reduce((sum, m) => sum + (m[k] ?? 0), 0)
      : null;
  const currentAlert = findings.find((f) => {
    if (f.id !== alertId || !f.evidence) return false;
    const ev = f.evidence;
    return (ev.intervals ?? [[ev.start, ev.end]]).some(([a, b]) => a <= index && index <= b);
  });
  const tabs = [
    ['stack', t('调用栈', 'Stack'), Layers3],
    ['topology', t('拓扑', 'Topology'), GitFork],
    ['flame', t('火焰图', 'Flame'), Flame],
    ['memory', t('内存', 'Memory'), MemoryStick],
    ['issues', t('诊断', 'Findings'), TriangleAlert],
  ] as const;
  const jumpIndex = (n: number, k?: string, id?: number, auto = false) => {
    if (!auto) setPlaying(false);
    if (live && !paused) setPaused(report);
    setPosition(clamp(n, 0, snapshots.length - 1));
    setFid(id);
    if (k) setKey(k);
    if (range && (n < range[0] || n > range[1])) setRange(null);
  };
  const jump = (f: Finding, n = f.evidence?.index ?? 0) => {
    const mem = f.category.startsWith('memory');
    const k =
      f.affectedThread ??
      data.threads.find(
        (t) =>
          t.pid === f.affectedPid && snapshots[n]?.th[t.key]?.[1].some((id) => data.frames[id]?.[3] === 0),
      )?.key ??
      data.threads.find((t) => t.pid === f.affectedPid)?.key;
    const at = f.evidence ? n : snapshots.findIndex((s) => k && s.th[k] && s.th[k][0] !== 3);
    jumpIndex(Math.max(0, at), k, n === f.evidence?.index ? f.evidence.frameId : undefined);
    setTab(mem ? 'memory' : 'stack');
    setAlertId(f.id);
    setDrawer('');
    setSearch('');
    setBusiness(false);
  };
  const open = (id: number) => {
    for (let offset = 0; offset < snapshots.length; offset++) {
      const i = (index + offset) % snapshots.length;
      const entries = snapshots[i].th;
      const k = entries[thread]?.[1].includes(id)
        ? thread
        : Object.keys(entries).find((k) => entries[k][1].includes(id));
      if (k) {
        jumpIndex(i, k, id);
        setSearch('');
        setBusiness(false);
        return;
      }
    }
  };
  const follow = () => {
    setPaused(null);
    setPlaying(false);
    setRange(null);
    setFid(undefined);
  };
  const toggle = () => {
    if (following) {
      jumpIndex(index);
      return;
    }
    if (!playing && index >= (range?.[1] ?? snapshots.length - 1)) setPosition(range?.[0] ?? 0);
    setPlaying(!playing);
  };
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement).closest('input,textarea,select,button,dialog')) return;
      if (e.key === 'Escape') {
        setFull(false);
        setDrawer('');
      }
      if (e.key === ' ') {
        e.preventDefault();
        toggle();
      }
      if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') {
        e.preventDefault();
        jumpIndex(index + (e.key === 'ArrowLeft' ? -1 : 1));
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  });
  useEffect(() => remember('layout', layout), [layout]);
  const resize = (side: 'left' | 'right') => (e: React.PointerEvent) => {
    if (!e.buttons) return;
    const w = side === 'left' ? e.clientX : window.innerWidth - e.clientX;
    setLayout((old) => ({ ...old, [side]: clamp(w, 180, window.innerWidth * 0.35) }));
  };
  const narrow = (name: string) => setDrawer(drawer === name ? '' : name);
  const togglePanel = (side: 'left' | 'right') => {
    if (window.innerWidth < 1000) return narrow(side);
    const name = side === 'left' ? 'hideLeft' : 'hideRight';
    setLayout({ ...layout, [name]: !layout[name] });
  };
  const q = meta.quality;
  const errors = Array.from(new Set(snapshots.flatMap((s) => s.quality?.errors ?? [])));
  const kpis = [
    [Cpu, 'CPU', metric(total(0)) + '%'],
    [
      MemoryStick,
      meta.platform === 'Windows' ? t('工作集', 'Working set') : 'RSS',
      metric(total(1)) + ' MiB',
    ],
    [AlignLeft, t('线程', 'Threads'), total(2) ?? '—'],
    [Network, 'TCP', total(4) ?? '—'],
    [Columns2, meta.platform === 'Windows' ? 'Handles' : 'FD', total(3) ?? '—'],
    [
      Activity,
      t('栈覆盖', 'Stack coverage'),
      q ? Math.round((100 * q.stackSamples) / snapshots.length) + '%' : '—',
    ],
    [TriangleAlert, t('异常', 'Findings'), findings.length],
  ] as const;
  return (
    <main
      className={'workspace ' + (full ? 'full' : '')}
      style={
        {
          '--left': layout.hideLeft ? '0px' : layout.left + 'px',
          '--right': layout.hideRight ? '0px' : layout.right + 'px',
        } as React.CSSProperties
      }
    >
      <div className="workhead">
        <button className="icon" title={t('进程树', 'Processes')} onClick={() => togglePanel('left')}>
          <PanelLeft />
        </button>
        <h2 title={meta.serviceName}>{meta.serviceName}</h2>
        <code className="hint">PID {process?.pid ?? data.processes[0]?.pid ?? '—'}</code>
        <span className={'tag ' + (following ? 'ok' : meta.demo ? 'warning' : '')}>
          {following ? t('实时', 'LIVE') : meta.demo ? t('模拟数据', 'SIMULATION') : t('回放', 'REPLAY')}
        </span>
        <small className="hint">
          {meta.hostname} · {meta.framework} · {meta.sampleIntervalMs} ms
        </small>
        <span className="fill" />
        {actions}
        <button className="icon" title={t('源码面板', 'Source panel')} onClick={() => togglePanel('right')}>
          <PanelRight />
        </button>
        <button className="icon" title={t('全屏', 'Fullscreen')} onClick={() => setFull(!full)}>
          {full ? <Minimize /> : <Maximize />}
        </button>
      </div>
      <div className="workgrid">
        <aside
          className={
            'rail ' + (drawer === 'left' ? 'drawer' : '') + (layout.hideLeft ? ' hiddenPanel' : '')
          }
        >
          <div className="toolbar">
            <b>{t('进程与线程', 'Processes')}</b>
            <small>
              {data.processes.length} / {data.threads.length}
            </small>
          </div>
          <div className="searchbox">
            <Search />
            <input
              placeholder={t('过滤线程或 PID', 'Filter threads / PID')}
              value={filter}
              onChange={(e) => setFilter(e.target.value)}
            />
          </div>
          <div className="processList">
            {groups.map(({ p, threads }) => {
              const visible = threads.filter((th) =>
                (th.name + ' ' + th.key + ' ' + p.name).toLowerCase().includes(filter.toLowerCase()),
              );
              if (!visible.length && filter) return null;
              return (
                <div className="process" key={p.pid}>
                  <button
                    className="procLabel"
                    title={p.cmdline}
                    onClick={() =>
                      setCollapsed((old) =>
                        old.includes(p.pid) ? old.filter((pid) => pid !== p.pid) : [...old, p.pid],
                      )
                    }
                  >
                    {collapsed.includes(p.pid) ? <ChevronRight /> : <ChevronDown />}
                    <b>{p.role}</b>
                    <code>{p.pid}</code>
                    <span className="fill" />
                    <small>{snap.p[String(p.pid)]?.[0]?.toFixed(0) ?? '—'}%</small>
                  </button>
                  {!collapsed.includes(p.pid) &&
                    visible.map((th) => {
                      const ent = all[th.key];
                      return (
                        <button
                          className={'thread ' + (th.key === thread ? 'active' : '')}
                          key={th.key}
                          title={th.name + ' · ' + th.tid}
                          onClick={() => {
                            const at = ent ? index : snapshots.findIndex((s) => s.th[th.key]);
                            jumpIndex(at, th.key);
                            setDrawer('');
                            setTab('stack');
                          }}
                        >
                          <i
                            style={{ background: ent ? getSwimlaneCellColor(ent[0], ent[2]) : '#343e4a' }}
                          />
                          <span>{th.name}</span>
                          <small>{th.tid}</small>
                        </button>
                      );
                    })}
                </div>
              );
            })}
          </div>
          <div className="toolbar">
            <ListFilter />
            <b>{t('异常定位', 'Events')}</b>
            <span className="fill" />
            <select
              aria-label={t('级别', 'Severity')}
              value={severity}
              onChange={(e) => setSeverity(e.target.value)}
            >
              <option value="">{t('全部', 'All')}</option>
              <option value="critical">{t('严重', 'Critical')}</option>
              <option value="warning">{t('警告', 'Warning')}</option>
              <option value="info">{t('提示', 'Info')}</option>
            </select>
          </div>
          <div className="events">
            {findings
              .filter((f) => !severity || f.severity === severity)
              .map((f) => (
                <button
                  key={f.id}
                  className={'event ' + f.severity + (alertId === f.id ? ' focus' : '')}
                  title={pick(f, 'detail')}
                  onClick={() => jump(f)}
                >
                  <i />
                  <span>
                    {pick(f, 'title')}
                    <small>
                      {f.evidence ? seconds(snapshots[f.evidence.index]?.t ?? 0) : '—'}{' '}
                      {f.affectedPid ? ' · ' + f.affectedPid : ''}
                    </small>
                  </span>
                </button>
              ))}
            {!findings.length && <div className="empty">{pick(diagnostics, 'summaryHeadline')}</div>}
          </div>
        </aside>
        <div
          className="divider"
          onPointerDown={(e) => e.currentTarget.setPointerCapture(e.pointerId)}
          onPointerMove={resize('left')}
        />
        <div className="stage">
          <div className="kpis">
            {kpis.map(([Icon, label, val]) => (
              <div key={label}>
                <small>
                  <Icon />
                  {label}
                </small>
                <strong>{val}</strong>
              </div>
            ))}
          </div>
          {(!!q?.partial || !!q?.dropped || data.schemaVersion === '1.0') && (
            <div className="notice">
              {data.schemaVersion === '1.0'
                ? t(
                    '旧版报告 · 部分数值可能来自估算，采样质量未知',
                    'Legacy report · some values may be estimates, quality unknown',
                  )
                : t('部分采样缺失', 'Partial capture') +
                  ' · ' +
                  (q?.partial ?? 0) +
                  ' / ' +
                  snapshots.length +
                  ' · ' +
                  (q?.dropped ?? 0) +
                  ' ' +
                  t('丢帧', 'missed') +
                  ' ' +
                  errors
                    .map((error) => {
                      const [pid, reason] = error.split(' ');
                      const causes: Record<string, string> = {
                        permission: t('无权读取调用栈', 'Stack access denied'),
                        missing: t('未找到 py-spy', 'py-spy missing'),
                        timeout: t('采样超时', 'Sampler timed out'),
                        empty: t('调用栈为空', 'No Python frames'),
                        dump_failed: t('读取调用栈失败', 'Stack capture failed'),
                        metrics_unavailable: t('系统指标不可用', 'OS metrics unavailable'),
                      };
                      return causes[reason] ? 'PID ' + pid + ' ' + causes[reason] : error;
                    })
                    .join(', ')}
            </div>
          )}
          <Timeline
            data={data}
            index={index}
            thread={thread}
            seek={(n, k, auto) => jumpIndex(n, k, undefined, auto)}
            play={playing}
            toggle={toggle}
            following={following}
            live={live}
            follow={follow}
            jump={jump}
            range={range}
            setRange={(r) => {
              if (r && following) jumpIndex(index);
              setRange(r);
            }}
          />
          <div className="inspector surface">
            <div className="tabs">
              {tabs.map(([id, label, Icon]) => (
                <button key={id} className={tab === id ? 'selected' : ''} onClick={() => setTab(id)}>
                  <Icon />
                  {label}
                </button>
              ))}
              <span className="fill" />
              <small>
                #{index + 1} / {snapshots.length}
              </small>
            </div>
            <div className="detail">
              {tab === 'stack' && (
                <>
                  <div className="stackhead">
                    <b>{row?.name ?? '—'}</b>
                    <code>{thread}</code>
                    <span className="tag">{tStateLabel(lang, entry?.[0] ?? 6)}</span>
                    <span className="fill" />
                    <input
                      placeholder={t('栈内搜索', 'Find frame')}
                      value={search}
                      onChange={(e) => setSearch(e.target.value)}
                    />
                    <label>
                      <input
                        type="checkbox"
                        checked={business}
                        onChange={(e) => setBusiness(e.target.checked)}
                      />
                      {t('业务帧', 'App only')}
                    </label>
                  </div>
                  {process && (
                    <details className="cmd">
                      <summary>{process.cmdline}</summary>
                      <code>{process.cmdline}</code>
                    </details>
                  )}
                  {frames.map((f, i) =>
                    (business && f.category !== 0) ||
                    !(f.file + f.func).toLowerCase().includes(search.toLowerCase()) ? null : (
                      <button
                        key={i}
                        className={'frame ' + (selected?.id === f.id ? 'active' : '')}
                        onClick={() => {
                          jumpIndex(index, thread, f.id);
                          if (window.innerWidth < 1000) setDrawer('right');
                        }}
                      >
                        <small>{String(i).padStart(2, '0')}</small>
                        <i style={{ background: CATEGORY_COLORS[f.category] }} />
                        <span>
                          <b>{f.func}()</b>
                          {index > 0 && !previous.has(f.id) && (
                            <em className="changed">{t('变化', 'Changed')}</em>
                          )}
                          <small title={f.file}>
                            {f.file.split('/').slice(-3).join('/')}:{f.line}
                          </small>
                        </span>
                        <small style={{ color: CATEGORY_COLORS[f.category] }}>
                          {tSubTag(lang, f.subTag)}
                        </small>
                      </button>
                    ),
                  )}
                  {!frames.length && (
                    <div className="empty">
                      {t('此线程没有可用的 Python 调用栈', 'No Python stack available for this thread')}
                    </div>
                  )}
                </>
              )}
              {tab === 'memory' && (
                <MemoryPanel
                  data={data}
                  index={index}
                  go={(n, pid) => jumpIndex(n, data.threads.find((t) => t.pid === pid)?.key)}
                />
              )}
              {tab === 'topology' && (
                <RuntimeTopologyGraph
                  payload={data}
                  currentIndex={index}
                  selectedThreadKey={thread}
                  onSelectThread={(k, id) => jumpIndex(index, k, id)}
                  onOpenMemory={() => setTab('memory')}
                />
              )}
              {tab === 'flame' && (
                <FlamegraphView
                  payload={data}
                  onInspectFunction={(file, func, line) =>
                    open(
                      data.frames.findIndex(
                        ([a, b, n]) => data.strings[a] === file && data.strings[b] === func && line === n,
                      ),
                    )
                  }
                />
              )}
              {tab === 'issues' && (
                <div className="diagnostics">
                  <h3>{pick(diagnostics, 'summaryHeadline')}</h3>
                  {!findings.length && <p>{pick(diagnostics, 'plainSummary')}</p>}
                  {findings.map((f) => (
                    <article key={f.id}>
                      <button className={f.severity} onClick={() => jump(f)}>
                        {pick(f, 'title')} ↗
                      </button>
                      <p>{pick(f, 'detail')}</p>
                      <small>{pick(f, 'suggestion')}</small>
                    </article>
                  ))}
                </div>
              )}
            </div>
          </div>
          <div className="foot">
            <span>
              {currentAlert && (
                <button onClick={() => setTab('issues')} className={currentAlert.severity}>
                  {pick(currentAlert, 'title')} ↗
                </button>
              )}
            </span>
            <small>
              {meta.samplerBackend} · {metric(snap.quality?.elapsedMs)} ms
            </small>
          </div>
        </div>
        <div
          className="divider"
          onPointerDown={(e) => e.currentTarget.setPointerCapture(e.pointerId)}
          onPointerMove={resize('right')}
        />
        <aside
          className={
            'right ' + (layout.hideRight ? 'hiddenPanel ' : '') + (drawer === 'right' ? 'drawer' : '')
          }
        >
          <SourcePanel data={data} index={index} frame={selected} open={open} />
        </aside>
        {drawer && <button className="shade" aria-label="Close" onClick={() => setDrawer('')} />}
      </div>
    </main>
  );
}
