# pyxray 1.0 architecture

[English guide](../README.md) · [中文指南](../README.zh-CN.md)

## Capture lifecycle

```text
CLI watch / record                  Browser tabs
        │                                 │
        │                        FastAPI on loopback
        │                                 │
        │                      Session + rolling window
        └───────── SamplingEngine ────────┘
                    │      │
        process tree       └── py-spy threads → allowed source files
                    │                          │
                 OS metrics ────────── immutable snapshot
                                               │
                               rules + compact frame tables
                                               │
                               schema 2 JSON + React replay
```

`pyxray/discovery` identifies roots and features of the host. Sampling a single root uses one recursive child lookup. Multiple roots share a parent index. Only targets receive detailed reads. CPU uses monotonic deltas keyed by PID and creation time. Exited workers fall out of the next snapshot. The sampler stops on identity reuse to keep one PID from representing two processes in the same report.

The sampler runs up to four external `py-spy dump --nonblocking --json --full-filenames` commands concurrently. Each has a two-second timeout. No user process receives injected code or a termination signal. Consult the [py-spy JSON dump implementation](https://github.com/benfred/py-spy/blob/v0.4.4/src/dump.rs) and [psutil process API](https://psutil.readthedocs.io/stable/#psutil.Process) for the underlying interfaces.

A bounded time window keeps immutable snapshots. Timed recording holds references to snapshots taken after its start, including those that leave the live window. A request for the current window copies the list of references under a lock. Diagnostics, encoding and disk writes happen outside the ring lock. Large timed captures retain more data than the live window. Recording high thread counts at 100 ms can require substantial memory.

`SourceStore` checks the resolved target against each authorized directory and the open file identity against the recorded stat. It rejects traversal, redirected paths outside the root and non-Python files. The cache uses file identity, size and modification time. A snapshot maps each referenced filename to a version. A hash is calculated over original bytes and the report contains decoded text.

## Local API

Run one Uvicorn worker bound to `127.0.0.1`. The root document provides an in-memory random token. HTTP API clients send `X-Pyxray`. WebSocket clients pass the token as the subprotocol. Browser origin and Host must match the loopback listener. These checks limit cross-site access. Any program able to read the local root page can obtain the token. Do not expose this application through a reverse proxy or on a shared machine.

All routes below use `/api/v1`. One service process manages one session.

| Method and path | Behavior |
| --- | --- |
| `GET /environment`, `GET /processes` | Local capabilities, authorized roots and discoverable services |
| `GET /session`, `POST /session` | Query or start. Start accepts `pid`, optional creation time `created`, `interval` in ms, `window` in seconds and `strict` |
| `DELETE /session/{id}` | Stop monitoring and retain the final window until replaced |
| `WS /session/{id}/stream` | Initial full report, then status and snapshot updates |
| `POST /session/{id}/save` | Persist the current window |
| `POST /session/{id}/record`, `DELETE /session/{id}/record` | Start for `duration` seconds or finish early |
| `GET /reports`, `POST /reports` | List library metadata or import up to 128 MiB of JSON |
| `GET /reports/{key}`, `DELETE /reports/{key}` | Replay or remove a library capture |
| `GET /reports/{key}/sources/{digest}` | Captured text only. Never resolves a supplied file path |
| `POST /reports/{key}/export` | Download `format` equal to `html` or `json` |

Save, record and export requests require `confirm: true` for full output or `redact: true` for a redacted copy. The browser shows the disclosure first. Imports accept JSON, validate references and assign random storage keys. HTML exports inline the trusted local bundle, escape JSON script delimiters and prohibit network requests with a content security policy. Each file is written to a sibling temporary file before replacement.

A reader pulls the most recent cached report. Unchanged dictionaries allow a delta containing the latest metadata, analysis, new snapshots and source hashes. The client drops expired snapshots, rebases offsets and discards unused sources. A changed frame table, missed window or reconnect triggers a full sync. Slow sockets have a five-second send deadline and do not queue a backlog in the sampler.

## Report schema

| Key | Interpretation |
| --- | --- |
| `schemaVersion` | String `2.0`. Version `1.0` imports repair hotspot IDs by exact filename, function and line. Missing quality and version information stays unavailable |
| `meta` | Service, platform, time range, interval, capability flags, sampler quality, simulation and redaction flags when applicable |
| `processes`, `threads` | Process identities with original argument arrays and thread keys of the form `pid:tid` |
| `strings`, `frames` | Interned frame tuples `[filenameId, functionId, line, category, tagId]` |
| `snapshots[]` | Relative `t` and epoch `ts` in ms, `p` process metrics, `th` thread stacks, `sources` and per-tick `quality` |
| `p[pid]` | `[cpuPct, rssMiB, threads, fdOrHandles, tcp, status, pssMiB, ussMiB, sharedMiB]`. Missing values are null |
| `th[key]` | `[state, frameIds, dominantCategory]`. Frame IDs are ordered from the leaf to its callers |
| `sources` | SHA-256 to full decoded source. A snapshot associates paths with hashes |
| `diagnostics` | Localized interpretations, hotspots, affected PID/thread, sample indices and intervals. Stack evidence includes a frame ID |
| `memory` | Timeline, per-process peaks, latest measured mappings and evidence for sharing hypotheses |

Elapsed sample time measures the collection work. Dropped intervals are estimated from consecutive start times and the chosen interval. A partial tick has at least one reported reader error. Stack coverage counts ticks with at least one Python stack. Linux full mapping inspection is throttled to once per ten seconds per process. Use trends to guide investigation. They cannot establish the number of leaked or duplicated bytes.

## Build and verify

Develop with Python 3.10–3.13 and Node 22. Use an activated virtual environment.

```bash
python -m pip install -e ".[test,browser]" ruff
npm ci
npm run lint
npm test
npm run build
python -m pyxray.demo_presets
ruff check pyxray tests scripts
python -m unittest discover -s tests -v
python scripts/check_studio.py --channel chrome --screens build/qa
python scripts/soak.py 1800
python -m build --wheel
```

For UI work, run `npm run dev` to watch assets and `pyxray serve` in another terminal. Refresh the page after a rebuild. Include both built assets and regenerated simulated fixtures in release changes. Install the wheel in a clean virtual environment and run `python scripts/check_wheel.py`. The script launches the installed service from a temporary directory with Node removed from PATH.

Set `PYXRAY_REAL_TESTS=1` for the multiprocess test when the host permits profiling the disposable test service. CI runs this in Windows and isolated Linux containers. The browser and soak tests also need access to their own child processes. For Playwright-managed Chromium, run `python -m playwright install chromium` and omit `--channel chrome`. The browser test profiles its own target, checks reconnects, export confirmation, redaction and offline replay, then measures scrubbing on 600 snapshots with 128 threads and 12 frames each. It uses two animation frames after pointer movement as a rendering latency proxy. Results depend on the browser and hardware.

Only publish screenshots and recordings made with the simulated fixtures. Keep actual captures and their sources outside version control.
