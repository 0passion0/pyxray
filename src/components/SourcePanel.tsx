import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { ChevronDown, ChevronUp, Code2, FileCode2, Search } from 'lucide-react';
import type { DecodedFrame, PyXrayReportPayload as Report } from '../types/pyxray';
import { useText } from '../utils/studio';

function PythonLine({ line }: { line: string }) {
  const parts = line.split(
    /(#.*$|"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'|\b(?:and|or|not|while|if|elif|else|break|continue|return|def|import|from|yield|as|with|lambda|class|pass|raise|try|except|finally|async|await|for|in|is|None|True|False)\b|\b\d+(?:\.\d+)?\b|\b\w+(?=\())/g,
  );
  return (
    <>
      {parts.map((p, i) =>
        i % 2 ? (
          <span
            key={i}
            className={
              p.startsWith('#')
                ? 'comment'
                : /^['"]/.test(p)
                  ? 'string'
                  : /^\d/.test(p)
                    ? 'number'
                    : parts[i + 1]?.startsWith('(')
                      ? 'fn'
                      : 'keyword'
            }
          >
            {p}
          </span>
        ) : (
          p
        ),
      )}
    </>
  );
}

interface Props {
  data: Report;
  index: number;
  frame: DecodedFrame | null;
  open: (id: number) => void;
}
export function SourcePanel({ data, index, frame, open }: Props) {
  const txt = useText(),
    [q, setQ] = useState(''),
    [match, setMatch] = useState(0);
  const code = useRef<HTMLDivElement>(null),
    [offset, setOffset] = useState(0);
  const file = frame?.file ?? '';
  const digest = data.snapshots[index].sources?.[file];
  const source = digest ? data.sources?.[digest] : undefined;
  const files = useMemo(() => {
    const result = new Map<string, Map<number, number>>();
    data.frames.forEach(([a, , line], id) => {
      const name = data.strings[a];
      if (!result.has(name)) result.set(name, new Map());
      result.get(name)!.set(line, id);
    });
    return result;
  }, [data]);
  const lines = useMemo(() => source?.split(/\r?\n/) ?? [], [source]);
  const matches = useMemo(
    () => (q ? lines.flatMap((s, i) => (s.toLowerCase().includes(q.toLowerCase()) ? [i] : [])) : []),
    [lines, q],
  );
  const target = matches.length ? matches[match % matches.length] : (frame?.line ?? 1) - 1;
  useLayoutEffect(() => {
    const el = code.current;
    if (el) el.scrollTop = Math.max(0, target * 22 - el.clientHeight * 0.36);
  }, [target, file, source]);
  useEffect(() => {
    setQ('');
    setMatch(0);
  }, [file]);
  const first = Math.min(Math.max(0, lines.length - 120), Math.max(0, Math.floor(offset / 22) - 10));
  return (
    <section className="source panel">
      <div className="toolbar">
        <Code2 />
        <b>{txt('源码', 'Source')}</b>
        <span className="fill" />
        {frame && <code>L{frame.line}</code>}
      </div>
      {frame ? (
        <>
          <div className="filepath">
            <FileCode2 />
            <select
              aria-label={txt('切换文件', 'Select file')}
              title={file}
              value={file}
              onChange={(e) => open([...files.get(e.target.value)!.values()][0])}
            >
              {[...files.keys()].map((f) => (
                <option value={f} key={f}>
                  {f === file ? f.split('/').pop() : f}
                </option>
              ))}
            </select>
          </div>
          <div className="path">{file}</div>
          {source != null ? (
            <>
              <div className="searchbox">
                <Search />
                <input
                  value={q}
                  placeholder={txt('搜索当前文件', 'Find in file')}
                  onChange={(e) => {
                    setQ(e.target.value);
                    setMatch(0);
                  }}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') setMatch(match + 1);
                  }}
                />
                <small>
                  {matches.length ? (match % matches.length) + 1 : 0}/{matches.length}
                </small>
                <button
                  className="icon"
                  aria-label="↑"
                  onClick={() => setMatch(match + matches.length - 1)}
                  disabled={!matches.length}
                >
                  <ChevronUp />
                </button>
                <button
                  className="icon"
                  aria-label="↓"
                  onClick={() => setMatch(match + 1)}
                  disabled={!matches.length}
                >
                  <ChevronDown />
                </button>
              </div>
              <div className="codeview" ref={code} onScroll={(e) => setOffset(e.currentTarget.scrollTop)}>
                <div
                  style={{
                    height: lines.length * 22,
                    paddingTop: first * 22,
                    minWidth: '100%',
                    width: 'max-content',
                  }}
                >
                  {lines.slice(first, first + 120).map((s, i) => {
                    const n = first + i + 1;
                    const id = files.get(file)?.get(n);
                    return (
                      <div
                        key={n}
                        className={
                          'codeline ' +
                          (frame.line === n ? 'hitline ' : '') +
                          (target === n - 1 && q ? 'found ' : '') +
                          (id != null ? 'sampled' : '')
                        }
                        onClick={() => {
                          if (id != null) open(id);
                        }}
                      >
                        <em>{n}</em>
                        <PythonLine line={s} />
                      </div>
                    );
                  })}
                </div>
              </div>
              <div className="foot">
                <span>
                  {lines.length} {txt('行', 'lines')}
                </span>{' '}
                SHA-256 · {digest?.slice(0, 10)}
              </div>
            </>
          ) : (
            <div className="empty">
              <FileCode2 />
              <b>{frame.func}()</b>
              <span>
                {data.meta.redacted
                  ? txt('此副本已移除源码', 'Source omitted from this copy')
                  : txt('此栈帧未采集源码', 'Source unavailable for this frame')}
              </span>
              {!data.meta.demo && !data.meta.redacted && (
                <small>
                  {txt(
                    '使用 --source-root 授权项目目录后重新采样。',
                    'Record with --source-root to include project files.',
                  )}
                </small>
              )}
            </div>
          )}
        </>
      ) : (
        <div className="empty">{txt('选择一个栈帧查看源码', 'Select a stack frame')}</div>
      )}
    </section>
  );
}
