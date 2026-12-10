import { useState } from 'react';
import { Check, Copy } from 'lucide-react';

const CLI_RECIPES = [
  {
    title: '自动扫描本机 Python 服务（systemd / supervisor / 独立进程）',
    command: 'python3 -m pyxray list',
    note: '聚合展示服务名、主 PID、子进程数量以及自动识别的框架类型（Django / FastAPI / Celery）。',
  },
  {
    title: '按 systemd 服务名实时监控最近 60 秒（按 e 无阻塞后台导出）',
    command: 'python3 -m pyxray watch --systemd orders-fastapi --window 60',
    note: '自动调用 systemctl show 解析 MainPID 与 ControlGroup，还原 Master -> Worker 进程树。',
  },
  {
    title: '按 Supervisor 进程组定向采样 60 秒并生成单文件 HTML',
    command: 'python3 -m pyxray record --supervisor "myapi:*" --duration 60 -o report.html',
    note: '兼容单程序与进程组通配符，采样结束后自动执行框架诊断并输出离线可打开的单文件 HTML。',
  },
  {
    title: '按主进程 PID 或命令行关键字兜底采样',
    command: 'python3 -m pyxray record --pid 12345 -d 30 -o report.html',
    note: '自动包含全部子进程与线程，底层强制开启 py-spy --nonblocking --idle --subprocesses。',
  },
];

export function ArchitectureCliView() {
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
          命令行快速参考（CLI）
        </h2>
        <div className="space-y-3">
          {CLI_RECIPES.map((item) => (
            <div key={item.command} className="surface-subtle rounded-lg p-4">
              <div className="text-xs font-semibold text-zinc-200 mb-2">{item.title}</div>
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
                  {copied === item.command ? '已复制' : '复制'}
                </button>
              </div>
              <p className="text-xs text-zinc-500">{item.note}</p>
            </div>
          ))}
        </div>
      </section>

      <section className="surface-card rounded-xl p-6">
        <h2 className="font-display text-base font-semibold text-zinc-100 mb-4">
          无侵入采样架构与数据压缩设计
        </h2>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs">
          <div className="surface-subtle rounded-lg p-4 space-y-2">
            <h3 className="font-semibold text-zinc-100">01. 绝对零侵入采样核心</h3>
            <p className="text-zinc-400 leading-relaxed">
              严禁修改业务代码、严禁注入探针或暂停进程（不使用 gdb / sys.settrace）。优先封装{' '}
              <code className="text-zinc-200">py-spy --nonblocking --idle --subprocesses</code>，结合 psutil / Linux{' '}
              <code className="text-zinc-200">/proc</code> 采集 CPU、RSS、FD 与 TCP 连接数。
            </p>
          </div>
          <div className="surface-subtle rounded-lg p-4 space-y-2">
            <h3 className="font-semibold text-zinc-100">02. 字符串表与栈帧去重压缩</h3>
            <p className="text-zinc-400 leading-relaxed">
              通过 <code className="text-zinc-200">CompactEncoder</code> 将所有文件路径、函数名、标签编码为整数索引，并将调用栈帧去重至全局{' '}
              <code className="text-zinc-200">frames[]</code> 字典；60 秒多进程全量快照压缩率达 98%+，单文件 HTML 仅约 80 KB。
            </p>
          </div>
          <div className="surface-subtle rounded-lg p-4 space-y-2">
            <h3 className="font-semibold text-zinc-100">03. 框架专项规则引擎</h3>
            <p className="text-zinc-400 leading-relaxed">
              自动区分业务代码、框架中间件与底层标准库，内置 FastAPI 主事件循环同步阻塞红灯检测、Django ORM 慢查询归因、锁竞争与连续 5 秒疑似卡死线程识别。
            </p>
          </div>
        </div>
      </section>
    </div>
  );
}
