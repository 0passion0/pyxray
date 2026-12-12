import type { PyXrayReportPayload as Report } from '../types/pyxray';
import { clamp, metric, useText } from '../utils/studio';
export function MemoryPanel({
  data,
  index,
  go,
}: {
  data: Report;
  index: number;
  go: (n: number, pid?: number) => void;
}) {
  const t = useText(),
    memory = data.memory;
  if (!memory?.timeline?.length) return <div className="empty">{t('未采集内存', 'No memory data')}</div>;
  const points = memory.timeline,
    cur = points[index] ?? points[0];
  const max = Math.max(1, ...points.map((p) => p.rssMb ?? 0)),
    last = Math.max(1, points.length - 1);
  const fields = ['rssMb', 'pssMb', 'ussMb'] as const,
    colors = ['#59dcba', '#69a6ff', '#bf94ff'];
  return (
    <section className="memory">
      <div className="toolbar">
        {fields.map((f, i) => (
          <code key={f} style={{ color: colors[i] }}>
            {f.slice(0, 3).toUpperCase()} {metric(cur[f])} MiB
          </code>
        ))}
        <span className="fill" />
        <small>{t('点击曲线定位', 'Click to inspect')}</small>
      </div>
      <svg
        viewBox="0 0 800 142"
        preserveAspectRatio="none"
        className="trend"
        onClick={(e) => {
          const r = e.currentTarget.getBoundingClientRect();
          go(clamp(Math.round((last * (e.clientX - r.left)) / r.width), 0, points.length - 1));
        }}
      >
        {[20, 55, 90, 125].map((y) => (
          <path key={y} d={'M0 ' + y + ' H800'} stroke="#283440" strokeDasharray="3 5" />
        ))}
        {fields.map((f, i) => (
          <path
            key={f}
            d={points
              .map((p, j) =>
                p[f] == null
                  ? ''
                  : (points[j - 1]?.[f] != null ? 'L' : 'M') +
                    (800 * j) / last +
                    ' ' +
                    (136 - (p[f] * 124) / max),
              )
              .join(' ')}
            stroke={colors[i]}
            fill="none"
            strokeWidth={2}
            vectorEffect="non-scaling-stroke"
          />
        ))}
        <path d={'M' + (800 * index) / last + ' 0v142'} stroke="#e0f6ff" />
      </svg>
      <table>
        <thead>
          <tr>
            <th>PID</th>
            <th>RSS</th>
            <th>PSS</th>
            <th>USS</th>
            <th>Δ RSS</th>
            <th>{t('峰值', 'Peak')} ↗</th>
          </tr>
        </thead>
        <tbody>
          {memory.processes.map((p) => {
            const curr = data.snapshots[index].p[String(p.pid)];
            return (
              <tr key={p.pid} onClick={() => go(p.peakIndex ?? index, p.pid)}>
                <td>{p.pid}</td>
                <td>{metric(curr?.[1])}</td>
                <td>{metric(curr?.[6])}</td>
                <td>{metric(curr?.[7])}</td>
                <td className={p.deltaMb > 4 ? 'warning' : ''}>{metric(p.deltaMb)}</td>
                <td className="mint">{metric(p.peakRssMb)}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <p>
        {t(
          '单位 MiB，缺失指标显示为 —。点击进程可跳到其 RSS 峰值。',
          'MiB. Unavailable metrics show —. Select a process to inspect peak RSS.',
        )}
      </p>
      {memory.processes
        .filter((p) => p.regions?.length)
        .map((p) => (
          <details key={p.pid} className="regions">
            <summary>
              PID {p.pid} · {t('内存映射', 'Memory mappings')} ·{' '}
              {((points[p.regionIndex ?? 0]?.t ?? 0) / 1000).toFixed(1)}s
            </summary>
            <table>
              <thead>
                <tr>
                  <th>{t('映射名称', 'Region')}</th>
                  <th>PSS</th>
                  <th>RSS</th>
                </tr>
              </thead>
              <tbody>
                {p.regions?.map(([name, cat, pss, rss], i) => (
                  <tr key={i} onClick={() => go(p.regionIndex ?? 0, p.pid)}>
                    <td title={name}>
                      {cat === 'python_heap' ? t('堆和匿名页', 'Heap and anonymous') : name}
                    </td>
                    <td>{metric(pss)}</td>
                    <td>{metric(rss)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </details>
        ))}
      {memory.summary.sharingHypothesis && (
        <p className="warning">
          {t(
            '多个 Worker 私有内存占比较高。建议检查重复加载和写时复制，无法仅凭这些指标确定重复分配量。',
            'High private memory across workers. Investigate duplicated loads and copy-on-write. These measurements cannot prove duplication.',
          )}
        </p>
      )}
    </section>
  );
}
