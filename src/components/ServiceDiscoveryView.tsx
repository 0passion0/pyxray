import { useState } from 'react';
import { Check, Copy, Play, RefreshCw } from 'lucide-react';
import type { DiscoveredServiceItem, EnvCheckResult } from '../types/pyxray';
import { useI18n } from '../utils/I18nContext';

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
  const { t, pick } = useI18n();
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
            {t('discPlaygroundTitle')}
          </h2>
          <p className="text-xs text-zinc-400 mt-1">
            {t('discPlaygroundSub')}
          </p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div className="surface-subtle rounded-lg p-5 flex flex-col justify-between gap-4">
            <div>
              <h3 className="text-sm font-semibold text-zinc-100">
                {t('discTarget1Title')}
              </h3>
              <p className="text-xs text-zinc-400 mt-1.5 leading-relaxed">
                {t('discTarget1Desc')}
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
                ? t('discTarget1Busy')
                : t('discTarget1Btn')}
            </button>
          </div>

          <div className="surface-subtle rounded-lg p-5 flex flex-col justify-between gap-4">
            <div>
              <h3 className="text-sm font-semibold text-zinc-100">
                {t('discTarget2Title')}
              </h3>
              <p className="text-xs text-zinc-400 mt-1.5 leading-relaxed">
                {t('discTarget2Desc')}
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
                ? t('discTarget2Busy')
                : t('discTarget2Btn')}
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
              {t('discHostTitle')}
            </h2>
            <p className="text-xs text-zinc-500 mt-0.5">
              {t('discHostSub')}
            </p>
          </div>
          <button
            type="button"
            onClick={onRefreshDiscovery}
            disabled={loadingDiscovery}
            className="inline-flex items-center gap-1.5 rounded-lg border border-white/[0.08] bg-[#18181B] hover:bg-zinc-800 px-3 py-1.5 text-xs text-zinc-200 cursor-pointer whitespace-nowrap shrink-0"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loadingDiscovery ? 'animate-spin' : ''}`} />
            {t('discRescan')}
          </button>
        </div>

        {services.length === 0 ? (
          <div className="py-10 text-center text-xs text-zinc-500">
            {t('discEmpty')}
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-xs">
              <thead>
                <tr className="border-b border-white/[0.06] text-zinc-500 bg-[#0D0D10]">
                  <th className="py-2.5 pl-6 pr-3 font-medium">{t('colSource')}</th>
                  <th className="py-2.5 px-3 font-medium">{t('colService')}</th>
                  <th className="py-2.5 px-3 font-medium text-right">{t('colMainPid')}</th>
                  <th className="py-2.5 px-3 font-medium text-right">{t('colChildren')}</th>
                  <th className="py-2.5 px-3 font-medium">{t('colFramework')}</th>
                  <th className="py-2.5 pl-3 pr-6 font-medium">{t('colCmdline')}</th>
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
              {t('envTitle')}
            </h2>
            <span className={`text-xs font-semibold ${envCheck.readyForPyspy ? 'text-emerald-400' : 'text-amber-400'}`}>
              {envCheck.readyForPyspy ? t('envReady') : t('envFallback')}
            </span>
          </div>

          <div className="flex flex-wrap gap-x-6 gap-y-1 text-xs font-mono text-zinc-400 pb-4 mb-4 border-b border-white/[0.06]">
            <span>py-spy · <strong className="text-zinc-200">{envCheck.pyspyPath || t('envMissing')}</strong></span>
            <span>root · <strong className="text-zinc-200">{envCheck.isRoot ? t('envYes') : t('envNo')}</strong></span>
            <span>CAP_SYS_PTRACE · <strong className="text-zinc-200">{envCheck.hasCapSysPtrace ? t('envCapOk') : t('envCapMissing')}</strong></span>
            <span>psutil · <strong className="text-zinc-200">{envCheck.hasPsutil ? t('envPsutilOk') : t('envPsutilFallback')}</strong></span>
          </div>

          {envCheck.issues.length > 0 && (
            <div className="space-y-3">
              {envCheck.issues.map((issue) => {
                const issueTitle = pick(issue, 'title', issue.title);
                const issueExplanation = pick(issue, 'explanation', issue.explanation);
                return (
                  <div key={issue.code} className="surface-subtle rounded-lg p-4">
                    <div className="flex items-center justify-between gap-2 mb-1">
                      <h3 className="text-xs font-semibold text-zinc-100">{issueTitle}</h3>
                      <span className={`text-xs font-medium ${issue.severity === 'error' ? 'text-amber-400' : 'text-zinc-500'}`}>
                        {issue.severity === 'error' ? t('envRecommended') : t('envOptional')}
                      </span>
                    </div>
                    <p className="text-xs text-zinc-400 mb-2.5">{issueExplanation}</p>
                    <div className="flex items-center justify-between gap-3 rounded-md bg-[#09090B] border border-white/[0.07] px-3 py-2">
                      <code className="text-xs text-zinc-200 overflow-x-auto">{issue.fixCommand}</code>
                      <button
                        type="button"
                        onClick={() => copyCommand(issue.fixCommand)}
                        aria-label={t('copyFixAria', { title: issueTitle })}
                        className="inline-flex items-center gap-1 text-xs text-zinc-400 hover:text-white whitespace-nowrap shrink-0 cursor-pointer"
                      >
                        {copiedCmd === issue.fixCommand ? (
                          <Check className="w-3.5 h-3.5 text-emerald-400" />
                        ) : (
                          <Copy className="w-3.5 h-3.5" />
                        )}
                        {copiedCmd === issue.fixCommand ? t('btnCopied') : t('btnCopy')}
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </section>
      )}
    </div>
  );
}
