import {
  Activity,
  ArrowUpRight,
  Box,
  ChevronRight,
  Database,
  Download,
  FileJson,
  FileText,
  FlaskConical,
  FolderOpen,
  GitFork,
  Monitor,
  RefreshCw,
  Search,
  Trash2,
  Upload,
} from 'lucide-react';
import { useEffect, useState } from 'react';
import type { DiscoveredServiceItem as Service, EnvCheckResult, ReportListItem } from '../types/pyxray';
import { api, useText } from '../utils/studio';
import { formatBytes } from '../utils/replayEngine';

export function Discovery({
  env,
  start,
  busy,
  examples,
  options,
  settings,
}: {
  env: EnvCheckResult | null;
  start: (pid: number, created?: number) => void;
  busy: boolean;
  examples: () => void;
  options: { interval: number; window: number };
  settings: () => void;
}) {
  const t = useText(),
    [list, setList] = useState<Service[]>([]),
    [q, setQ] = useState(''),
    [pid, select] = useState(0);
  const [loading, setLoading] = useState(true),
    [error, setError] = useState(false);
  function refresh() {
    setLoading(true);
    setError(false);
    api<Service[]>('processes')
      .then(setList)
      .catch(() => setError(true))
      .finally(() => setLoading(false));
  }
  useEffect(refresh, []);
  const visible = list.filter((s) =>
    [s.serviceName, s.cmdline, s.framework, s.mainPid, ...s.pids]
      .join(' ')
      .toLowerCase()
      .includes(q.toLowerCase()),
  );
  const item = visible.find((s) => s.mainPid === pid) ?? visible[0];
  return (
    <main className="catalog">
      <div className="pageTitle">
        <div>
          <div className="eyebrow">
            <Monitor />
            {env?.platform ?? 'LOCAL'} · 127.0.0.1
          </div>
          <h1>{t('进程发现', 'Process discovery')}</h1>
          <p>
            {t(
              '选择本机 Python 服务，查看进程树并启动实时监控。',
              'Choose a local Python service to inspect its process tree and start monitoring.',
            )}
          </p>
        </div>
        <button className="btn" onClick={examples}>
          <FlaskConical />
          {t('查看示例', 'Explore demos')}
          <ChevronRight />
        </button>
      </div>
      <div className="overview">
        <section className="surface services">
          <div className="toolbar">
            <b>{t('Python 服务', 'Python services')}</b>
            <small className="pill">{list.length}</small>
            <span className="fill" />
            <button className="btn" disabled={loading} onClick={refresh}>
              <RefreshCw className={loading ? 'spin' : ''} />
              {t('刷新', 'Refresh')}
            </button>
          </div>
          <div className="searchbox">
            <Search />
            <input
              value={q}
              placeholder={t('搜索名称、PID、框架或启动命令', 'Search name, PID, framework or command')}
              onChange={(e) => setQ(e.target.value)}
            />
          </div>
          <div className="serviceGrid labels">
            <span>{t('服务 / 进程', 'Service / process')}</span>
            <span>PID</span>
            <span>{t('框架', 'Framework')}</span>
            <span>{t('子进程', 'Children')}</span>
          </div>
          {loading && !list.length ? (
            <div className="empty">
              <RefreshCw className="spin" />
              {t('正在扫描本机…', 'Scanning local processes…')}
            </div>
          ) : error ? (
            <div className="empty">{t('扫描失败，请刷新重试', 'Scan failed. Please refresh.')}</div>
          ) : visible.length ? (
            visible.map((s) => (
              <button
                key={s.mainPid}
                className={'serviceGrid svc ' + (s.mainPid === item?.mainPid ? 'active' : '')}
                onClick={() => select(s.mainPid)}
              >
                <span>
                  <span className="serviceIcon">
                    <Box />
                  </span>
                  <span>
                    <b>{s.serviceName}</b>
                    <small>{s.source}</small>
                  </span>
                </span>
                <code>{s.mainPid}</code>
                <span>{s.framework}</span>
                <span>
                  <GitFork />
                  {s.childCount}
                </span>
              </button>
            ))
          ) : (
            <div className="empty">
              <Search />
              {q
                ? t('没有匹配项', 'No matches')
                : t('未发现其他 Python 进程', 'No other Python processes detected')}
            </div>
          )}
        </section>
        <aside className="surface setup">
          <div className="toolbar">
            <b>{t('监控目标', 'Monitor target')}</b>
            <span className="fill" />
            <Activity />
          </div>
          {item ? (
            <div className="inset">
              <h2>{item.serviceName}</h2>
              <div className="treelist">
                {item.pids.map((p) => (
                  <div key={p}>
                    <code>{p === item.mainPid ? '●' : '└'}</code>
                    {p === item.mainPid ? t('主进程', 'Parent') : t('子进程', 'Child')}
                    <code>PID {p}</code>
                  </div>
                ))}
              </div>
              <h4>{t('启动命令', 'Command')}</h4>
              <code className="command">{item.cmdline}</code>
            </div>
          ) : (
            <div className="empty">
              <GitFork />
              {t('等待选择进程', 'Waiting for a process')}
            </div>
          )}
          <div className="config">
            <button onClick={settings}>
              <span>{t('采样间隔', 'Sample interval')}</span>
              <b>{options.interval} ms</b>
              <ChevronRight />
            </button>
            <button onClick={settings}>
              <span>{t('滑动窗口', 'Rolling window')}</span>
              <b>{options.window} s</b>
              <ChevronRight />
            </button>
            <button onClick={settings}>
              <span>{t('授权源码目录', 'Source roots')}</span>
              <b>{env?.roots.length ?? 0}</b>
              <ChevronRight />
            </button>
          </div>
          <div className="inset">
            <button
              className="primary wide"
              disabled={!item || busy}
              onClick={() => start(item.mainPid, item.created)}
            >
              <Activity />
              {busy ? t('采样会话进行中', 'Session in progress') : t('启动实时监控', 'Start monitoring')}
              <ArrowUpRight />
            </button>
            <small>
              {t(
                '启动前请确认你有权查看目标进程的参数和源码。',
                'Only monitor processes whose arguments and code you may view.',
              )}
            </small>
          </div>
        </aside>
      </div>
    </main>
  );
}

export function Library({
  open,
  save,
  remove,
  importFile,
  stamp,
}: {
  open: (id: string) => void;
  save: (id: string, format: string) => void;
  remove: (id: string) => void;
  importFile: (f: File) => void;
  stamp: number;
}) {
  const t = useText(),
    [rows, setRows] = useState<ReportListItem[]>([]),
    [q, setQ] = useState(''),
    [status, setStatus] = useState(''),
    [error, setError] = useState(false);
  useEffect(() => {
    api<ReportListItem[]>('reports')
      .then(setRows)
      .catch(() => setError(true));
  }, [stamp]);
  const visible = rows.filter(
    (r) =>
      (!status || status === r.health) &&
      [r.meta.serviceName, r.meta.framework, r.meta.hostname]
        .join(' ')
        .toLowerCase()
        .includes(q.toLowerCase()),
  );
  return (
    <main className="catalog">
      <div className="pageTitle">
        <div>
          <div className="eyebrow">
            <Database /> {t('本机存储', 'LOCAL STORAGE')}
          </div>
          <h1>{t('报告库', 'Report library')}</h1>
        </div>
        <label className="primary">
          <Upload />
          {t('导入 JSON', 'Import JSON')}
          <input
            hidden
            type="file"
            accept=".json"
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (file) importFile(file);
              e.target.value = '';
            }}
          />
        </label>
      </div>
      <div className="surface library">
        <div className="toolbar">
          <div className="searchbox">
            <Search />
            <input
              placeholder={t('搜索服务、主机或框架', 'Search service, host or framework')}
              value={q}
              onChange={(e) => setQ(e.target.value)}
            />
          </div>
          <span className="fill" />
          <select value={status} onChange={(e) => setStatus(e.target.value)}>
            {['', 'critical', 'warning', 'healthy', 'unknown'].map((s, i) => (
              <option value={s} key={s}>
                {t(['全部状态', '严重', '警告', '正常', '未知'][i], s || 'All statuses')}
              </option>
            ))}
          </select>
        </div>
        {!visible.length && (
          <div className="empty">
            <FolderOpen />
            {error ? t('加载失败', 'Failed to load') : t('没有匹配的报告', 'No matching reports')}
          </div>
        )}
        {visible.map((r) => (
          <div className="libRow" key={r.id}>
            <button className="linkReport" onClick={() => open(r.id)}>
              <FileText className={r.health} />
              <span>
                <b>{r.meta.serviceName}</b>
                <small>
                  {new Date(r.meta.startTimeMs).toLocaleString()} · {r.meta.durationSec}s ·{' '}
                  {formatBytes(r.size)}
                </small>
              </span>
            </button>
            <button className="btn" onClick={() => save(r.id, 'html')}>
              <Download />
              HTML
            </button>
            <button className="btn" onClick={() => save(r.id, 'json')}>
              <FileJson />
              JSON
            </button>
            <button className="icon" title={t('删除', 'Delete')} onClick={() => remove(r.id)}>
              <Trash2 />
            </button>
          </div>
        ))}
      </div>
    </main>
  );
}

export function Examples({ open }: { open: (id: string) => void }) {
  const t = useText();
  return (
    <main className="catalog">
      <div className="pageTitle">
        <div>
          <div className="eyebrow">
            <FlaskConical />
            {t('模拟数据', 'SIMULATED DATA')}
          </div>
          <h1>{t('示例回放', 'Sample recordings')}</h1>
          <p>
            {t(
              '使用预生成的 60 秒样本熟悉工具，不会启动服务或附加进程。',
              'Explore 60-second fixtures without starting or attaching to a service.',
            )}
          </p>
        </div>
      </div>
      <div className="samples">
        {['fastapi_event_loop_demo', 'django_orm_lock_demo'].map((id, i) => (
          <button className="surface" key={id} onClick={() => open(id)}>
            <h3>
              {i ? 'Django / Gunicorn' : 'FastAPI / Uvicorn'} <ArrowUpRight />
            </h3>
            <p>
              {i
                ? t('数据库调用与线程锁竞争', 'Database activity and lock contention')
                : t('事件循环阻塞与内存增长', 'Event loop blocking and memory growth')}
            </p>
            <div className="mini">
              {Array.from({ length: 72 }, (_, n) => (
                <i
                  key={n}
                  style={{
                    height: 8 + Math.abs(Math.sin(n * 0.33 + i) * Math.cos(n * 0.1)) * 50,
                    background: (n + i * 10) % 34 < 11 ? '#fe7086' : '#53ccba',
                  }}
                />
              ))}
            </div>
            <small>
              60 s · 120 {t('个快照', 'snapshots')} · 3 {t('个进程', 'processes')}
            </small>
          </button>
        ))}
      </div>
    </main>
  );
}
