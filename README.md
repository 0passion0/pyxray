# pyxray 1.0

[简体中文](README.zh-CN.md) · [Architecture and report format](docs/architecture.md) · [Changelog](CHANGELOG.md)

Inspect a running Python service on your machine. Keep a minute of history, save the window when a request stalls, then follow the finding to the thread, stack and source line. Share the investigation as a self-contained HTML file.

![FastAPI demo showing a blocking call at line 22 of orders.py, six seconds into the recording](docs/images/studio.png)

## Run locally

Use a virtual environment on Linux or Windows with Python 3.10–3.13. From this checkout, run the following commands. The Python package includes the built UI. It runs without Node.js.

```bash
python -m pip install .
pyxray env-check
pyxray serve --source-root ./my-project
```

Replace `./my-project` with an existing directory. Repeat `--source-root` for additional projects, or omit it to record frame locations only. This repository has not been published to PyPI. To build and install a wheel from the checkout, run `python -m pip install build`, `python -m build --wheel`, then `python -m pip install ./dist/pyxray-1.0.0-py3-none-any.whl`.

Open [the local studio](http://127.0.0.1:3000). Use `--port` to change the port. The server binds to IPv4 loopback. Run it on a trusted, single-user computer. Other local programs and users can reach the same port. Avoid proxying or forwarding it.

## Investigate an incident

1. In **Processes**, search for a service, PID, framework or command. Check its tree and start monitoring. The default interval is 500 ms. Settings apply to the next session.
2. **Save window** captures the last 60 seconds by default. **Record** collects the next 1–1800 seconds independently and can finish early. Multiple tabs share one session. Closing a tab leaves monitoring active. Stop monitoring to release the sampler while keeping your service running.
3. Select an event or timeline marker to inspect its thread and code. Drag to scrub, Shift-drag a range and scroll to zoom. With more than six threads, use Ctrl-scroll for zoom. The workspace accepts Space for playback and arrow keys for stepping. Select **Live** to return to the latest snapshot.
4. Inspect the [process graph](docs/images/topology.png), [window-wide flame graph](docs/images/flame.png) or [RSS peaks](docs/images/memory.png). Search within a file and click a sampled line to find its stack. Drag panel dividers or use drawers on [small screens](docs/images/mobile.png).
5. **Reports** supports search, health filters, JSON import, HTML and JSON download, and confirmed deletion. The library lives in `~/.pyxray/reports` by default. Use `--reports-dir` to move it. Legacy schema 1.0 JSON can be replayed read-only. Existing HTML files remain standalone.

Try **Demos** without starting any service. The [FastAPI](reports/fastapi_event_loop_demo.html) and [Django](reports/django_orm_lock_demo.html) sample files contain synthetic data. Download either HTML file and open it locally.

## Before sharing

**Full captures retain hostnames, paths, original launch arguments, and potentially complete Python files, passwords, tokens and keys.** The studio warns before saving, recording or downloading. Protect the report directory and exported files. `pyxray list --json` also prints launch commands.

- Only stack-referenced `.py` and `.pyw` files under allowed directories are eligible. Common virtual environment and package directories are skipped. Each version carries a SHA-256 hash of the file on disk at capture time. The running interpreter may have loaded an earlier version.
- Environment variables and runtime locals are excluded. Redaction removes source text, hostname, service name and command lines. Paths, thread names, function names and application identifiers may remain. Review the result before sharing.
- The CLI requests confirmation for full exports. For non-interactive use, choose `--confirm-sensitive-export` or `--redact`. Existing output paths are replaced atomically per file.

## Command line

```bash
pyxray list
pyxray watch --pid 1234 --window 60 --interval 500
pyxray record --pid 1234 -d 30 --source-root ./my-project -o incident.html --json-out incident.json
pyxray record --match orders.py -d 10 --redact -o share.html
pyxray watch --systemd orders.service
pyxray record --supervisor "orders:*" -d 30 --strict-pyspy --redact
```

- `--interval` takes 100–60000 milliseconds. `--duration`, `--window` and `--stuck-threshold` take seconds. In `watch` press `e` to export and `q` to leave.
- `--pid` selects one process tree. `--match` may match several Python processes. Linux supports systemd and Supervisor selectors. Select a Windows service through discovery or use its PID.
- The studio and offline reports follow the browser language. Switch between English and Chinese in the header. The CLI follows the system locale. Use `pyxray list --lang en`, `--lang zh` or `--lang auto` to save or reset its preference.

## Interpreting samples

| Measurement | Linux | Windows |
| --- | --- | --- |
| Process trees, CPU, threads, TCP and Python stacks | Supported | Supported |
| Resident memory and system resources | RSS and file descriptors | Working set and handles |
| USS | Permission dependent | Permission dependent |
| PSS, shared pages and memory mappings | From smaps when accessible | Unavailable |

CPU needs two readings. Dashes indicate unavailable metrics. If stack access fails, the studio shows available OS metrics and reports the failure. Strict mode stops on a stack failure. An environment check can find the tools, while access depends on the specific process and host policy.

Short operations can fall between samples. Hotspot percentages describe sample frequency. Stable stacks, growing RSS and high private memory fractions are investigative leads. Confirm deadlocks, leaks, duplicate loading or copy-on-write issues with additional evidence.

[Build, tests and API](docs/architecture.md) · [Contributing](CONTRIBUTING.md) · [Apache-2.0](LICENSE)
