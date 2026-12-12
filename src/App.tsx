import { useEffect, useRef, useState } from 'react';
import {
  Activity,
  Archive,
  Check,
  CircleDot,
  Download,
  FileBarChart,
  FlaskConical,
  Globe2,
  MonitorDot,
  Radio,
  RefreshCw,
  Save,
  Settings2,
  ShieldAlert,
  Square,
  X,
} from 'lucide-react';
import type { EnvCheckResult, Session, PyXrayReportPayload as Report } from './types/pyxray';
import { useI18n } from './utils/I18nContext';
import {
  api,
  merge,
  offline,
  remember,
  request,
  stored,
  token,
  useText,
  type Message,
} from './utils/studio';
import { Workspace } from './components/Workspace';
import { Discovery, Examples, Library } from './components/Catalog';
import logo from '../public/favicon.png?inline';

type Page = 'processes' | 'session' | 'reports' | 'examples' | 'replay';
type Prompt = {
  action: 'save' | 'record' | 'download' | 'delete' | 'settings';
  id?: string;
  format?: string;
};
const defaults = { interval: 500, window: 60, strict: false };

export default function App() {
  const { lang, toggleLang } = useI18n(),
    t = useText();
  const [page, setPage] = useState<Page>(offline ? 'replay' : 'processes');
  const [capture, setCapture] = useState<{ id: string; data: Report } | null>(() =>
    offline ? { id: 'offline', data: JSON.parse(offline.textContent!) } : null,
  );
  const [env, setEnv] = useState<EnvCheckResult | null>(null),
    [session, setSession] = useState<Session | null>(null);
  const [stream, setStream] = useState<Report | null>(null),
    [retry, setRetry] = useState(false);
  const [options, configure] = useState(() => stored('settings', defaults));
  const [modal, show] = useState<Prompt | null>(null),
    [duration, setDuration] = useState(60);
  const [busy, setBusy] = useState(false),
    [notice, notify] = useState(''),
    [error, fail] = useState('');
  const [stamp, bump] = useState(0);
  const dialog = useRef<HTMLDialogElement>(null);
  const sid = session?.id;
  const msg = (code: string) =>
    (
      ({
        unavailable: t('进程已退出或采样器不可用', 'Target exited or sampler unavailable'),
        busy: t('已有任务正在执行', 'Another task is active'),
        exited: t('目标已退出，保留最后一个窗口', 'Target exited. Last window retained.'),
        changed: t('会话已变化，请刷新页面', 'Session changed. Refresh this page.'),
        sampling_failed: t('采样失败，请检查权限和采样器', 'Sampling failed. Check access and py-spy.'),
        invalid_report: t('报告格式或引用无效', 'Invalid report or frame references'),
        invalid_target: t('请选择其他 Python 进程', 'Select another Python process'),
        empty: t('尚无快照', 'No snapshots yet'),
        save_failed: t('保存失败，请检查存储目录', 'Save failed. Check the storage directory.'),
        too_large: t('JSON 超过 128 MiB', 'JSON exceeds 128 MiB'),
        not_found: t('报告不存在', 'Report not found'),
      }) as Record<string, string>
    )[code] ?? t('操作失败，请检查参数或刷新重试。', 'Operation failed. Check your settings or reload.');
  async function run(job: () => Promise<void>) {
    setBusy(true);
    fail('');
    notify('');
    try {
      await job();
    } catch (err) {
      fail(msg((err as Error).message));
    } finally {
      setBusy(false);
    }
  }
  useEffect(() => {
    if (offline) return;
    api<EnvCheckResult>('environment')
      .then(setEnv)
      .catch(() => fail(msg('')));
    let active = true;
    const poll = () =>
      api<Session | null>('session')
        .then((s) => {
          if (active) {
            if (!s?.running) setRetry(false);
            setSession((current) => (current?.id !== s?.id || !s?.running ? s : current));
          }
        })
        .catch(() => {
          if (active) setRetry(true);
        });
    poll();
    const id = setInterval(poll, 4000);
    return () => {
      active = false;
      clearInterval(id);
    };
  }, []);
  useEffect(() => {
    if (!sid || offline) return;
    setStream(null);
    let active = true,
      ws: WebSocket,
      timer: number;
    function connect() {
      ws = new WebSocket('ws://' + location.host + '/api/v1/session/' + sid + '/stream', token);
      ws.onopen = () => setRetry(false);
      ws.onmessage = (e) => {
        if (!active) return;
        const m: Message = JSON.parse(e.data);
        setSession(m.status);
        setStream((prev) => merge(prev, m));
      };
      ws.onclose = (e) => {
        if (active && e.code !== 1000) {
          setRetry(true);
          timer = window.setTimeout(connect, 1200);
        }
      };
    }
    connect();
    return () => {
      active = false;
      clearTimeout(timer);
      ws.close();
    };
  }, [sid]);
  useEffect(() => {
    if (modal) dialog.current?.showModal();
    else dialog.current?.close();
  }, [modal]);
  useEffect(() => {
    if (notice) {
      const id = setTimeout(() => notify(''), 5000);
      return () => clearTimeout(id);
    }
  }, [notice]);
  function start(pid: number, created?: number) {
    run(async () => {
      const s = await api<Session>('session', 'POST', { pid, created, ...options });
      setStream(null);
      setSession(s);
      setPage('session');
    });
  }
  function open(id: string) {
    run(async () => {
      const data = await api<Report>('reports/' + id);
      setCapture({ id, data });
      setPage('replay');
    });
  }
  function control(path: string) {
    run(async () => setSession(await api<Session>('session/' + sid + path, 'DELETE')));
  }
  function imported(file: File) {
    run(async () => {
      const result = await api<{ id: string }>('reports', 'POST', await file.text());
      bump((n) => n + 1);
      open(result.id);
    });
  }
  function accept(redact = false) {
    const m = modal!;
    show(null);
    run(async () => {
      const body = {
        redact,
        confirm: !redact,
        duration: m.action === 'record' ? duration : 60,
        format: m.format ?? 'html',
      };
      if (m.action === 'download') {
        const res = await request('reports/' + m.id + '/export', 'POST', body);
        const link = document.createElement('a');
        link.href = URL.createObjectURL(await res.blob());
        link.download = 'pyxray_' + m.id + (redact ? '_redacted' : '') + '.' + body.format;
        link.click();
        setTimeout(() => URL.revokeObjectURL(link.href), 15000);
      } else if (m.action === 'save') {
        await api('session/' + sid + '/save', 'POST', body);
        notify(t('现场已保存到报告库', 'Window saved to library'));
        bump((n) => n + 1);
      } else if (m.action === 'record') {
        setSession(await api<Session>('session/' + sid + '/record', 'POST', body));
      } else if (m.action === 'delete') {
        await api('reports/' + m.id, 'DELETE');
        bump((n) => n + 1);
        if (m.id === capture?.id) setCapture(null);
      }
    });
  }
  const settings = () => show({ action: 'settings' });
  const download = (id: string, format: string) => show({ action: 'download', id, format });
  const sessionActions = session && (
    <>
      {session.reportId && (
        <button className="btn" onClick={() => open(session.reportId!)}>
          {t('查看录制', 'View capture')}
        </button>
      )}
      {stream && (
        <button className="btn" onClick={() => show({ action: 'save' })}>
          <Save />
          {t('保存现场', 'Save window')}
        </button>
      )}
      {session.running && (
        <>
          {session.remaining != null ? (
            <button className="btn danger" onClick={() => control('/record')}>
              <Square />
              {session.remaining}s
            </button>
          ) : (
            <button
              className="primary"
              disabled={session.saving}
              onClick={() => show({ action: 'record' })}
            >
              <CircleDot />
              {t('定时录制', 'Record')}
            </button>
          )}
          <button className="icon" title={t('停止监控', 'Stop monitoring')} onClick={() => control('')}>
            <Square />
          </button>
        </>
      )}
    </>
  );
  const pages = [
    ['processes', MonitorDot, t('进程发现', 'Processes')],
    ['session', Activity, t('实时监控', 'Live monitor')],
    ['reports', Archive, t('报告库', 'Reports')],
    ['examples', FlaskConical, t('示例', 'Demos')],
    ['replay', FileBarChart, t('回放', 'Replay')],
  ] as const;
  return (
    <div className="studio">
      <header className="mast">
        <button className="brand" onClick={() => !offline && setPage('processes')}>
          <img src={logo} alt="" />
          pyxray<small>1.0</small>
        </button>
        {offline ? (
          <div className="eyebrow">{t('离线诊断报告', 'OFFLINE REPORT')}</div>
        ) : (
          <nav>
            {pages.map(([id, Icon, label]) =>
              id === 'replay' && !capture ? null : (
                <button key={id} onClick={() => setPage(id)} className={page === id ? 'selected' : ''}>
                  <Icon />
                  {label}
                  {id === 'session' && session?.running && <i className="dot" />}
                </button>
              ),
            )}
          </nav>
        )}
        <span className="fill" />
        {!offline && (
          <button className="environment" onClick={settings}>
            <i className={env?.readyForPyspy ? 'dot' : 'dot warn'} />
            {env?.readyForPyspy ? 'py-spy' : t('环境', 'Environment')}
          </button>
        )}
        <button className="lang" onClick={toggleLang}>
          <Globe2 />
          {lang === 'zh' ? 'EN' : '中文'}
        </button>
        {!offline && (
          <button className="icon" title={t('设置', 'Settings')} onClick={settings}>
            <Settings2 />
          </button>
        )}
      </header>
      {busy && <div className="loadingbar" />}
      {(error || notice) && (
        <div className={'toast ' + (error ? 'danger' : 'ok')} role="status">
          {error || notice}
          <button
            className="icon"
            onClick={() => {
              fail('');
              notify('');
            }}
          >
            <X />
          </button>
        </div>
      )}
      {page === 'processes' && (
        <Discovery
          env={env}
          busy={busy || !!session?.running}
          start={start}
          examples={() => setPage('examples')}
          options={options}
          settings={settings}
        />
      )}
      {page === 'reports' && (
        <Library
          open={open}
          save={download}
          remove={(id) => show({ action: 'delete', id })}
          stamp={stamp}
          importFile={imported}
        />
      )}
      {page === 'examples' && <Examples open={open} />}
      {page === 'session' && (
        <>
          {(retry || session?.error) && (
            <div className="notice">
              {retry ? t('连接中断，正在重连…', 'Disconnected. Reconnecting…') : msg(session!.error!)}
            </div>
          )}
          {stream ? (
            <Workspace key={sid} report={stream} live={session?.running} actions={sessionActions} />
          ) : session?.running ? (
            <div className="empty">
              <RefreshCw className="spin" />
              {t('正在采样…', 'Waiting for samples…')}
              {sessionActions}
            </div>
          ) : (
            <div className="empty">
              <Radio />
              <h2>{t('暂无实时监控', 'No active session')}</h2>
              <button className="primary" onClick={() => setPage('processes')}>
                {t('选择进程', 'Choose a process')}
              </button>
            </div>
          )}
        </>
      )}
      {page === 'replay' && capture && !capture.data.snapshots.length && (
        <div className="empty">{t('报告中没有快照', 'This report has no snapshots')}</div>
      )}
      {page === 'replay' && capture && capture.data.snapshots.length > 0 && (
        <Workspace
          key={capture.id}
          report={capture.data}
          actions={
            !offline && (
              <button className="primary" onClick={() => download(capture.id, 'html')}>
                <Download />
                {t('导出 HTML', 'Export HTML')}
              </button>
            )
          }
        />
      )}
      <dialog ref={dialog} onCancel={() => show(null)}>
        {modal && (
          <>
            <div className="toolbar">
              <b>
                {modal.action === 'settings'
                  ? t('环境与采样设置', 'Environment & settings')
                  : modal.action === 'delete'
                    ? t('确认删除', 'Confirm deletion')
                    : t('内部报告 · 导出确认', 'Internal report · Confirm export')}
              </b>
              <span className="fill" />
              <button aria-label="Close" className="icon" onClick={() => show(null)}>
                <X />
              </button>
            </div>
            {modal.action === 'settings' ? (
              <form
                className="inset"
                onSubmit={(e) => {
                  e.preventDefault();
                  const fd = new FormData(e.currentTarget);
                  const config = {
                    interval: Number(fd.get('interval')),
                    window: Number(fd.get('window')),
                    strict: fd.has('strict'),
                  };
                  configure(config);
                  remember('settings', config);
                  show(null);
                }}
              >
                <div className="command">
                  {env?.platform} · psutil {env?.hasPsutil ? '✓' : '—'}
                  <br />
                  {env?.pyspyPath ?? 'pip install py-spy'}
                  <br />
                  {env?.roots.join(' · ') || 'pyxray serve --source-root ./my-project'}
                </div>
                <label>
                  {t('采样间隔', 'Interval')} (ms)
                  <input
                    required
                    type="number"
                    name="interval"
                    min="100"
                    max="60000"
                    defaultValue={options.interval}
                  />
                </label>
                <label>
                  {t('滑动窗口', 'Window')} (s)
                  <input
                    required
                    type="number"
                    name="window"
                    min="1"
                    max="600"
                    defaultValue={options.window}
                  />
                </label>
                <label>
                  {t('严格采样，获取调用栈失败时停止', 'Strict mode · stop on stack failure')}
                  <input name="strict" type="checkbox" defaultChecked={options.strict} />
                </label>
                <p>
                  {t(
                    '设置在下次启动监控时生效。采样权限取决于目标进程。',
                    'Applies to the next session. Access depends on the target process.',
                  )}
                </p>
                <button className="primary wide">
                  <Check />
                  {t('保存设置', 'Save settings')}
                </button>
              </form>
            ) : modal.action === 'delete' ? (
              <div className="inset">
                <p>{t('永久删除这份本地报告？', 'Permanently delete this local report?')}</p>
                <button className="btn danger" onClick={() => accept()}>
                  <X />
                  {t('确认删除', 'Delete')}
                </button>
              </div>
            ) : (
              <div className="inset">
                <ShieldAlert className="warning" />
                <p>
                  {t(
                    '完整报告可能包含完整业务源码、主机名、文件路径，以及原始启动参数中的密码、令牌和密钥。仅限可信内部使用。',
                    'Full reports may contain complete source files, hostnames, paths, passwords, tokens and keys from original process arguments. Trusted internal use only.',
                  )}
                </p>
                <p>
                  {t(
                    '脱敏副本移除源码、主机名和启动参数，保留栈帧路径及函数名。',
                    'Redacted copies omit sources, hostnames and arguments. Frame paths and names remain.',
                  )}
                </p>
                {modal.action === 'record' && (
                  <label>
                    {t('录制时长', 'Duration')} (s)
                    <input
                      type="number"
                      min={1}
                      max={1800}
                      value={duration}
                      onChange={(e) => setDuration(+e.target.value)}
                    />
                  </label>
                )}
                <div className="dialogBtns">
                  <button
                    disabled={
                      modal.action === 'record' &&
                      (!Number.isInteger(duration) || duration < 1 || duration > 1800)
                    }
                    className="btn"
                    onClick={() => accept(true)}
                  >
                    {t('脱敏副本', 'Redacted copy')}
                  </button>
                  <button
                    disabled={
                      modal.action === 'record' &&
                      (!Number.isInteger(duration) || duration < 1 || duration > 1800)
                    }
                    className="primary"
                    onClick={() => accept()}
                  >
                    {t('确认包含敏感信息', 'Include sensitive data')}
                  </button>
                </div>
              </div>
            )}
          </>
        )}
      </dialog>
    </div>
  );
}
