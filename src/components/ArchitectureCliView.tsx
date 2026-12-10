import { useState } from 'react';
import { Check, Copy } from 'lucide-react';
import { useI18n } from '../utils/I18nContext';

const CLI_RECIPES = [
  {
    titleKey: 'cliR1Title',
    command: 'python3 -m pyxray list',
    noteKey: 'cliR1Note',
  },
  {
    titleKey: 'cliR2Title',
    command: 'python3 -m pyxray watch --systemd orders-fastapi --window 60',
    noteKey: 'cliR2Note',
  },
  {
    titleKey: 'cliR3Title',
    command: 'python3 -m pyxray record --supervisor "myapi:*" --duration 60 -o report.html',
    noteKey: 'cliR3Note',
  },
  {
    titleKey: 'cliR4Title',
    command: 'python3 -m pyxray record --pid 12345 -d 30 -o report.html',
    noteKey: 'cliR4Note',
  },
];

export function ArchitectureCliView() {
  const { t } = useI18n();
  const [copied, setCopied] = useState<string | null>(null);

  const handleCopy = async (cmd: string) => {
    try {
      await navigator.clipboard.writeText(cmd);
      setCopied(cmd);
      setTimeout(() => setCopied(null), 1800);
    } catch {
      // ignore clipboard errors
    }
  };

  return (
    <div className="space-y-5">
      <section className="surface-card rounded-xl p-6">
        <h2 className="font-display text-base font-semibold text-zinc-100 mb-4">
          {t('cliQuickRef')}
        </h2>
        <div className="space-y-3">
          {CLI_RECIPES.map((item) => (
            <div key={item.command} className="surface-subtle rounded-lg p-4">
              <div className="text-xs font-semibold text-zinc-200 mb-2">{t(item.titleKey)}</div>
              <div className="flex items-center justify-between gap-3 rounded-md bg-[#09090B] border border-white/[0.07] px-3.5 py-2 mb-2">
                <code className="text-xs text-zinc-200 overflow-x-auto">{item.command}</code>
                <button
                  type="button"
                  onClick={() => handleCopy(item.command)}
                  className="inline-flex items-center gap-1 text-xs text-zinc-400 hover:text-white whitespace-nowrap shrink-0 cursor-pointer"
                >
                  {copied === item.command ? (
                    <Check className="w-3.5 h-3.5 text-emerald-400" />
                  ) : (
                    <Copy className="w-3.5 h-3.5" />
                  )}
                  {copied === item.command ? t('btnCopied') : t('btnCopy')}
                </button>
              </div>
              <p className="text-xs text-zinc-500">{t(item.noteKey)}</p>
            </div>
          ))}
        </div>
      </section>

      <section className="surface-card rounded-xl p-6">
        <h2 className="font-display text-base font-semibold text-zinc-100 mb-4">
          {t('cliArchTitle')}
        </h2>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs">
          <div className="surface-subtle rounded-lg p-4 space-y-2">
            <h3 className="font-semibold text-zinc-100">{t('arch01Title')}</h3>
            <p className="text-zinc-400 leading-relaxed">
              {t('arch01Body')}
            </p>
          </div>
          <div className="surface-subtle rounded-lg p-4 space-y-2">
            <h3 className="font-semibold text-zinc-100">{t('arch02Title')}</h3>
            <p className="text-zinc-400 leading-relaxed">
              {t('arch02Body')}
            </p>
          </div>
          <div className="surface-subtle rounded-lg p-4 space-y-2">
            <h3 className="font-semibold text-zinc-100">{t('arch03Title')}</h3>
            <p className="text-zinc-400 leading-relaxed">
              {t('arch03Body')}
            </p>
          </div>
        </div>
      </section>
    </div>
  );
}
