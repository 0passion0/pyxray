import { useState } from 'react';
import { Check, Copy, Play, RefreshCw } from 'lucide-react';
import type { DiscoveredServiceItem, EnvCheckResult } from '../types/pyxray';

interface ServiceDiscoveryViewProps {
  services: DiscoveredServiceItem[];
  envCheck: EnvCheckResult | null;
  loadingDiscovery: boolean;
  recordingKind: 'fastapi' | 'django' | null;
  recordError: string | null;
  onRefreshDiscovery: () => void;
  onRunLiveTargetRecord: (kind: 'fastapi' | 'django') => void;
}

export function ServiceDiscoveryView({
  services,
  envCheck,
  loadingDiscovery,
  recordingKind,
  recordError,
  onRefreshDiscovery,
  onRunLiveTargetRecord,
}: ServiceDiscoveryViewProps) {
  const [copiedCmd, setCopiedCmd] = useState<string | null>(null);

  const copyCommand = async (cmd: string) => {
    try {
      await navigator.clipboard.writeText(cmd);
      setCopiedCmd(cmd);
      setTimeout(() => setCopiedCmd(null), 1800);
    } catch {
      // Clipboard may be unavailable in restricted frames
    }
  };

  return (
    <div className="space-y-5">
      {/* Live Fault-Injection Target Launcher */}
      <section className="surface-card rounded-xl p-6">
        <div className="mb-5">
          <h2 className="font-display text-base font-semibold text-zinc-100">
            端到端实战靶场：真实多进程无侵入采样
          </h2>
          <p className="text-xs text-zinc-400 mt-1">
            在本机真实拉起多 Worker Python 服务进程树，调用{' '}
            <code className="text-zinc-200">python3 -m pyxray record</code> 进行 5 秒无侵入采样，自动生成并打开新的单文件回放报告。
          </p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div className="surface-subtle rounded-lg p-5 flex flex-col justify-between gap-4">
            <div>
              <h3 className="text-sm font-semibold text-zinc-100">
                靶场 1：多 Worker FastAPI / ASGI 事件循环阻塞
              </h3>
              <p className="text-xs text-zinc-400 mt-1.5 leading-relaxed">
                启动 <code className="text-zinc-200">examples/target_fastapi.py</code>（1 Master + 2 Worker + AnyIO 线程池），故意在 Worker 1 主事件循环内执行同步阻塞操作，检验主事件循环红灯告警。
              </p>
            </div>
            <button
              type="button"
              disabled={recordingKind !== null}
              onClick={() => onRunLiveTargetRecord('fastapi')}
              className="inline-flex items-center justify-center gap-2 rounded-lg bg-zinc-100 hover:bg-white disabled:opacity-50 text-zinc-950 px-4 py-2 text-xs font-semibold transition-colors cursor-pointer"
            >
              <Play className="w-3.5 h-3.5" />
              {recordingKind === 'fastapi'
                ? '正在无侵入采样 FastAPI 靶场 (5s)...'
                : '启动 FastAPI 靶场并实时采样'}
            </button>
          </div>

          <div className="surface-subtle rounded-lg p-5 flex flex-col justify-between gap-4">
            <div>
              <h3 className="text-sm font-semibold text-zinc-100">
                靶场 2：多 Worker Django / WSGI 慢 SQL + 锁竞争 + CPU 热点
              </h3>
              <p className="text-xs text-zinc-400 mt-1.5 leading-relaxed">
                启动 <code className="text-zinc-200">examples/target_django_style.py</code>（1 Master + 2 Worker），包含真实 SQLite 慢查询、多线程锁竞争与高 CPU 计算热点。
              </p>
            </div>
            <button
              type="button"
              disabled={recordingKind !== null}
              onClick={() => onRunLiveTargetRecord('django')}
              className="inline-flex items-center justify-center gap-2 rounded-lg border border-white/[0.12] bg-[#18181B] hover:bg-zinc-800 disabled:opacity-50 text-zinc-100 px-4 py-2 text-xs font-semibold transition-colors cursor-pointer"
            >
              <Play className="w-3.5 h-3.5" />
              {recordingKind === 'django'
                ? '正在无侵入采样 Django 靶场 (5s)...'
                : '启动 Django 靶场并实时采样'}
            </button>
          </div>
        </div>

        {recordError && (
          <p className="mt-3 text-xs text-rose-400" role="alert">
            {recordError}
          </p>
        )}
      </section>

      {/* Host Service Discovery */}
      <section className="surface-card rounded-xl overflow-hidden">
        <div className="px-6 py-4 border-b border-white/[0.06] flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-sm font-semibold text-zinc-100">
              本机 Python 服务自动发现（pyxray list）
            </h2>
            <p className="text-xs text-zinc-500 mt-0.5">
              自动聚合 systemd（MainPID + cgroup）、supervisorctl（单进程及 myapi:* 进程组）与独立 Python 进程树。
            </p>
          </div>
          <button
            type="button"
            onClick={onRefreshDiscovery}
            disabled={loadingDiscovery}
            className="inline-flex items-center gap-1.5 rounded-lg border border-white/[0.08] bg-[#18181B] hover:bg-zinc-800 px-3 py-1.5 text-xs text-zinc-200 cursor-pointer whitespace-nowrap shrink-0"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loadingDiscovery ? 'animate-spin' : ''}`} />
            重新扫描
          </button>
        </div>

        {services.length === 0 ? (
          <div className="py-10 text-center text-xs text-zinc-500">
            当前容器未检测到常驻 Python 业务服务。你可以直接点击上方「启动靶场并实时采样」进行实测。
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-xs">
              <thead>
                <tr className="border-b border-white/[0.06] text-zinc-500 bg-[#0D0D10]">
                  <th className="py-2.5 pl-6 pr-3 font-medium">发现来源</th>
                  <th className="py-2.5 px-3 font-medium">服务名</th>
                  <th className="py-2.5 px-3 font-medium text-right">主 PID</th>
                  <th className="py-2.5 px-3 font-medium text-right">子进程数</th>
                  <th className="py-2.5 px-3 font-medium">框架类型</th>
                  <th className="py-2.5 pl-3 pr-6 font-medium">启动命令</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/[0.05]">
                {services.map((svc) => (
                  <tr key={`${svc.source}-${svc.mainPid}`} className="hover:bg-white/[0.02]">
                    <td className="py-3 pl-6 pr-3 font-mono text-zinc-400">{svc.source}</td>
                    <td className="py-3 px-3 font-mono font-semibold text-zinc-100">{svc.serviceName}</td>
                    <td className="py-3 px-3 font-mono tabular-nums text-right text-zinc-200">{svc.mainPid}</td>
                    <td className="py-3 px-3 font-mono tabular-nums text-right text-zinc-400">{svc.childCount}</td>
                    <td className="py-3 px-3 text-zinc-200">{svc.framework}</td>
                    <td className="py-3 pl-3 pr-6 font-mono text-zinc-500 max-w-[360px] truncate">{svc.cmdline}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {/* Environment Preflight */}
      {envCheck && (
        <section className="surface-card rounded-xl p-6">
          <div className="flex flex-wrap items-baseline justify-between gap-2 mb-3">
            <h2 className="text-sm font-semibold text-zinc-100">
              宿主采样环境体检与权限诊断（pyxray env-check）
            </h2>
            <span className={`text-xs font-semibold ${envCheck.readyForPyspy ? 'text-emerald-400' : 'text-amber-400'}`}>
              {envCheck.readyForPyspy ? 'py-spy 完全就绪' : '已启用 /proc 降级保护（缺少 py-spy）'}
            </span>
          </div>

          <div className="flex flex-wrap gap-x-6 gap-y-1 text-xs font-mono text-zinc-400 pb-4 mb-4 border-b border-white/[0.06]">
            <span>py-spy · <strong className="text-zinc-200">{envCheck.pyspyPath || '未安装'}</strong></span>
            <span>root · <strong className="text-zinc-200">{envCheck.isRoot ? '是' : '否'}</strong></span>
            <span>CAP_SYS_PTRACE · <strong className="text-zinc-200">{envCheck.hasCapSysPtrace ? '已具备' : '缺失'}</strong></span>
            <span>psutil · <strong className="text-zinc-200">{envCheck.hasPsutil ? '已安装' : '/proc 兜底'}</strong></span>
          </div>

          {envCheck.issues.length > 0 && (
            <div className="space-y-3">
              {envCheck.issues.map((issue) => (
                <div key={issue.code} className="surface-subtle rounded-lg p-4">
                  <div className="flex items-center justify-between gap-2 mb-1">
                    <h3 className="text-xs font-semibold text-zinc-100">{issue.title}</h3>
                    <span className={`text-xs font-medium ${issue.severity === 'error' ? 'text-amber-400' : 'text-zinc-500'}`}>
                      {issue.severity === 'error' ? '生产建议安装' : '可选增强'}
                    </span>
                  </div>
                  <p className="text-xs text-zinc-400 mb-2.5">{issue.explanation}</p>
                  <div className="flex items-center justify-between gap-3 rounded-md bg-[#09090B] border border-white/[0.07] px-3 py-2">
                    <code className="text-xs text-zinc-200 overflow-x-auto">{issue.fixCommand}</code>
                    <button
                      type="button"
                      onClick={() => copyCommand(issue.fixCommand)}
                      aria-label={`复制修复命令：${issue.title}`}
                      className="inline-flex items-center gap-1 text-xs text-zinc-400 hover:text-white whitespace-nowrap shrink-0 cursor-pointer"
                    >
                      {copiedCmd === issue.fixCommand ? (
                        <Check className="w-3.5 h-3.5 text-emerald-400" />
                      ) : (
                        <Copy className="w-3.5 h-3.5" />
                      )}
                      {copiedCmd === issue.fixCommand ? '已复制' : '复制'}
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      )}
    </div>
  );
}
