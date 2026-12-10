<div align="center">

<img src="./docs/images/logo.png" alt="pyxray — Python X-Ray Toolkit" width="210" />

<br />

# pyxray

**Zero-intrusion, production-safe Python live runtime diagnostics, true memory forensics, and interactive timeline replay**

<p>
  <b>English</b> &nbsp;|&nbsp; <a href="./README.zh-CN.md">Chinese (Simplified)</a>
</p>

[![License](https://img.shields.io/badge/License-Apache--2.0-22c55e.svg?style=flat-square)](./LICENSE)
[![Python](https://img.shields.io/badge/Python-%E2%89%A5%203.10-3776ab.svg?style=flat-square&logo=python&logoColor=white)](./pyproject.toml)
[![Sampling](https://img.shields.io/badge/Sampling-py--spy%20%2B%20%2Fproc-0ea5e9.svg?style=flat-square)](#production-permissions--safety)
[![Report](https://img.shields.io/badge/Report-Zero--CDN%20Single%20HTML-f59e0b.svg?style=flat-square)](#screenshots--visual-tour)
[![Frameworks](https://img.shields.io/badge/Frameworks-FastAPI%20%7C%20Django%20%7C%20Celery-10b981.svg?style=flat-square)](#real-world-usage-scenarios)

<p>
  <a href="#screenshots--visual-tour">Screenshots</a> ·
  <a href="#real-world-usage-scenarios">Usage Scenarios</a> ·
  <a href="#quick-start">Quick Start</a> ·
  <a href="#cli-reference">CLI Reference</a> ·
  <a href="#architecture">Architecture</a> ·
  <a href="#license">License</a>
</p>

</div>

---

When production Python services—especially multi-process architectures like **Django / Gunicorn / uWSGI** and **FastAPI / Uvicorn / ASGI**—experience intermittent latency spikes, blocked event loops, lock contention, or creeping memory growth, reproducing them locally is hard, and attaching `gdb` or restarting with an invasive profiler is unacceptable.

**`pyxray`** observes live services externally via non-blocking sampling and read-only Linux `/proc` inspection—**without stopping, restarting, or modifying a single line of application code**. It maintains a rolling execution & memory window (default `60s`) across the full `Master → Worker → Thread → Call Stack` tree, analyzes true physical memory (**PSS / USS / CoW**), and exports a **zero-CDN, single-file interactive HTML replay report** you can open in any browser offline.

<div align="center">
  <img src="./docs/images/overview-swimlane.png" alt="pyxray overview diagnostics and 60s concurrent timeline" width="96%" />
  <br />
  <sub>▲ <b>Automated Health Diagnostics & 60s Multi-Thread Swimlane</b> — Pinpoints FastAPI event-loop blocking, sustained memory accumulation, multi-worker CoW duplication, and slow ORM/SQL hotspots</sub>
</div>

---

## Screenshots & Visual Tour

Both the exported standalone HTML report and the local Web Diagnostics Studio share a high-contrast dark observability interface with millisecond-precision timeline scrubbing (`0.5x` / `1x` / `2x` / `5x`):

<table>
  <tr>
    <td width="50%" valign="top">
      <div align="center">
        <img src="./docs/images/live-topology.png" alt="Concurrent Process, Thread and Call-Stack Live Topology Graph" />
      </div>
      <p><b>1. Concurrent Process · Thread · Call-Stack Topology</b><br />
      Maps <code>Master → P1 ══ Concurrent ══ P2</code> execution across workers, displaying per-process CPU%, true PSS vs RSS, FD/TCP counts, branching thread nodes with wait/block self-loops (<code>↻</code>), plain-language live status narration, and active call chains.</p>
    </td>
    <td width="50%" valign="top">
      <div align="center">
        <img src="./docs/images/stack-inspector.png" alt="Process, Thread, and Call-Stack Split Inspector" />
      </div>
      <p><b>2. Process → Thread → Call-Stack Inspector</b><br />
      Filter by active threads, business frames only, or keywords (<code>requests</code>, <code>views.py</code>, <code>lock</code>). Highlights frames that just changed at timestamp <code>T</code> while collapsing noisy stdlib/framework internals on demand.</p>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <div align="center">
        <img src="./docs/images/memory-forensics.png" alt="True Memory Forensics PSS/USS/CoW and 60s Trajectory" />
      </div>
      <p><b>3. True Physical Memory Forensics (PSS / USS / CoW)</b><br />
      Parses Linux <code>/proc/&lt;pid&gt;/smaps</code> to eliminate double-counted shared pages—separating <b>true physical memory (PSS)</b> and <b>private footprint (USS)</b> from inflated cumulative RSS, paired with 60-second leak vs. spike trajectory curves.</p>
    </td>
    <td width="50%" valign="top">
      <div align="center">
        <img src="./docs/images/memory-consumers.png" alt="Memory Attribution: Duplication vs Accumulation vs Native Libraries" />
      </div>
      <p><b>4. What Is Consuming Memory? (Attribution Engine)</b><br />
      Breaks down memory footprint into actionable categories: <b>Sustained Heap Accumulation</b> tied to specific functions, <b>Multi-Worker Duplicated Definitions (CoW Loss)</b>, <b>Python Arenas</b>, <b>Native <code>.so</code> Extensions</b>, and <b>Thread Stacks / IO Buffers</b>.</p>
    </td>
  </tr>
  <tr>
    <td colspan="2" valign="top">
      <div align="center">
        <img src="./docs/images/flamegraph-hotspots.png" alt="60s Aggregated Flamegraph and Top Hotspots Table" width="88%" />
      </div>
      <p align="center"><b>5. 60s Aggregated Flamegraph & Top Hotspots</b> — Click any frame block to zoom in and jump directly to the exact snapshot on the timeline where the bottleneck occurred.</p>
    </td>
  </tr>
</table>

---

## Real-World Usage Scenarios

### 1. Pre-Flight Environment Check & Automatic Service Discovery

On multi-worker production hosts, figuring out which PID is the Gunicorn/Uvicorn Master versus Workers wastes critical triage time. Run discovery first:

```bash
pyxray env-check --lang en
pyxray list --lang en
```

Sample output from `pyxray env-check --lang en`:

```text
=== pyxray Sampling Environment Preflight ===
• py-spy binary    : Not installed (using /proc fallback)
• Privileges       : root | CAP_SYS_PTRACE=Available
• ptrace_scope     : 1
• psutil / rich    : psutil=/proc fallback | rich=plain text

Diagnostics & One-Line Remediation:
  1. [ACTION] External non-blocking sampler `py-spy` not found
     Why: pyxray relies on `py-spy --nonblocking --idle --subprocesses` to read Python call stacks safely from target process memory without pausing live traffic. `py-spy` is missing from PATH; pyxray automatically falls back to non-intrusive Linux `/proc` kernel-state observation.
     Fix: pip install py-spy && py-spy --version
```

`pyxray list` automatically scans `systemd` units, `supervisor` programs/groups, and standalone Python processes, rebuilding process trees and detecting frameworks (`FastAPI`, `Django`, `Celery`, `Python`) with Master PID and Worker counts.

---

### 2. Hunting FastAPI / Uvicorn Event-Loop Blocking Spikes

When async endpoint P99 latency spikes mysteriously, a synchronous HTTP call (`requests`), blocking database driver, or `time.sleep()` is often stalling the event loop. Attach cleanly by **`systemd` unit name** for 60 seconds:

```bash
sudo pyxray record --systemd orders-fastapi.service --duration 60 --output reports/orders-fastapi.html
```

**What `pyxray` reveals**:
- Resolves `MainPID` and cgroup children via `systemctl show` to reconstruct `[Master] PID 20410 → [Worker] 20411 / 20412`.
- Flags critical alert: **Worker `#20411` `MainThread` spent 58.3% of the 60s window blocked synchronously inside the ASGI event loop (`app/api/orders.py:87 in sync_block_erp_lookup()` → `requests.sessions.send()`)**, freezing all concurrent async requests on that worker.
- Opening `reports/orders-fastapi.html` lets your team scrub across the 60-second timeline and replay the live worker topology at every spike.

---

### 3. Diagnosing Django Slow ORM, Lock Contention & Inflated RSS Alerts

Investigating container OOM/RSS alerts or intermittent request stalls in a **Supervisor** process group:

```bash
sudo pyxray record --supervisor "ecommerce_django:*" --duration 60 --output reports/django.html
```

**What `pyxray` reveals**:
- Classifies stack frames across **WSGI Middleware**, **Views**, **Django ORM / SQL**, **DRF Serialization**, and **`threading.Lock` contention**.
- **Eliminates RSS illusions**: Reports true physical consumption **`PSS = 292.6 MB`** instead of inflated summed **`RSS = 353.7 MB`** (deducting `61.1 MB` of OS Copy-on-Write shared pages).
- **Separates leaks from CoW duplication**: Pinpoints both a **`+25.0 MB / 60s` private heap leak** correlated with `order_serializer.py` and **`39.3 MB` of duplicated route/schema definitions** caused by workers importing modules independently without `--preload`.

---

### 4. Continuous Terminal `watch` Mode with Zero-Stall `e` Export

Waiting for a rare production glitch or running a load test? Keep an in-memory rolling 60s ring buffer live in your terminal:

```bash
sudo pyxray watch --systemd orders-fastapi.service --window 60 --interval 0.5
```

- Live-refreshes `Process Tree → Active Threads → Current Execution → CPU% / PSS`.
- The moment a glitch appears, press **`e`**: a dedicated background thread snapshots the frozen 60s ring buffer and compiles a dictionary-compressed single-file `.html` report **without pausing sampling or touching target processes**.

---

## Why pyxray?

| Dimension | `pyxray` Non-Blocking Approach | Traditional APM Agents / `gdb` |
| :--- | :--- | :--- |
| **Code Intrusion** | **Zero code edits, zero SDKs, zero restarts** | Requires SDK dependencies, middleware hooks, or restarts |
| **Production Safety** | Uses `py-spy --nonblocking` + read-only `/proc`; **never pauses processes** | `gdb` freezes target threads, risking cascading timeouts |
| **Multi-Process Discovery** | Native `--systemd` / `--supervisor` resolves full `Master → Worker` trees | Manual `ps` hunting across dynamic worker PIDs |
| **Memory Accuracy** | Linux `/proc/<pid>/smaps` analysis for **PSS / USS / CoW** + leak vs. duplication | Raw RSS overcounts shared pages across forked workers |
| **Shareable Artifacts** | **Zero-CDN standalone HTML** (>98% interned dictionary compression) | Tied to online SaaS dashboards or heavy multi-file bundles |

---

## Quick Start

### 1. Install the Python CLI (Recommended for Linux Production Hosts)

Requires **Python `>= 3.10`** (install `py-spy` and `psutil` on Linux hosts for full stack capture and socket metrics):

```bash
git clone <your-repo-url> && cd pyxray
pip install -e .

# Recommended non-blocking sampler & rich collector extras
pip install py-spy psutil rich typer
```

### 2. Launch the Web Replay Studio & Fault-Injection Playgrounds

Requires **Node.js `>= 20`**. You can explore pre-generated 60s FastAPI/Django reports or launch built-in fault-injection target services locally:

```bash
npm install
python3 -m pyxray.demo_presets   # Generate 60s FastAPI & Django demo reports
npm run dev                      # Open Replay Studio at http://localhost:3000
```

> Open the **Discovery & Sampling** tab in the Web Studio to spawn the included `examples/target_fastapi.py` or `examples/target_django_style.py` playgrounds and record live profiles end-to-end (use the top-right **EN / ZH** language toggle at any time in both the Web Studio and exported HTML reports).

---

## CLI Reference

| Command | Purpose | Example |
| :--- | :--- | :--- |
| `pyxray list` | Discover systemd, supervisor, and standalone Python services | `pyxray list` |
| `pyxray env-check` | Verify `py-spy`, `CAP_SYS_PTRACE`, and `ptrace_scope` | `pyxray env-check` |
| `pyxray watch` | Live rolling `N`-second ring buffer; press `e` to export HTML | `sudo pyxray watch --systemd api.service --window 60 --interval 0.5` |
| `pyxray record` | Record a fixed window non-blockingly and export HTML | `sudo pyxray record --supervisor "worker:*" --duration 60 -o report.html` |

<details>
<summary><b>Target Selection & Output Flags</b></summary>

- `--systemd <service_name>`: Resolve `MainPID` and cgroup process tree automatically (recommended).
- `--supervisor <program_name>`: Resolve single programs or `group:*` Supervisor process groups (recommended).
- `--pid <pid>`: Attach to a specific Master/Worker PID and recursively include child processes.
- `--match <keyword>`: Match target command lines cleanly (automatically excludes `pyxray` / `py-spy`).
- `--window <sec>` / `--duration <sec>`: Rolling window or recording length in seconds (default: `60`).
- `--interval <sec>`: Sampling interval in seconds (default: `0.5`, i.e., `2 Hz`).
- `--output <path>` / `-o <path>`: Standalone single-file HTML report destination; add `--json <path>` to also emit raw JSON.

</details>

---

## Production Permissions & Safety

Reading another process's memory safely without intrusion on Linux typically requires `root` or `CAP_SYS_PTRACE`:

```bash
# Option 1: Run via sudo
sudo pyxray record --systemd myapi.service --duration 60 -o reports/myapi.html

# Option 2: Grant read-only ptrace capability specifically to py-spy (no full root needed)
sudo setcap cap_sys_ptrace=ep "$(which py-spy)"

# Option 3: Docker / Kubernetes sidecar or container debugging
docker run --cap-add=SYS_PTRACE ...
```

If `py-spy` or `CAP_SYS_PTRACE` is unavailable, `pyxray` never crashes—it prints clear diagnostic remediation steps and supports graceful read-only `/proc` state fallback.

---

## Architecture

```text
                      ┌──────────────────────────────────────────┐
                      │         Target Python Service            │
                      │  Master (Gunicorn / Uvicorn / Celery)    │
                      │    ├── Worker P1 (MainThread + Pool...)  │
                      │    └── Worker P2 (MainThread + Pool...)  │
                      └───────────────────┬──────────────────────┘
                                          │ Non-blocking Read Only
                  ┌───────────────────────┴───────────────────────┐
                  ▼                                               ▼
    py-spy (--nonblocking --idle                    Linux /proc & psutil
            --subprocesses)                     (smaps_rollup / smaps / task)
                  │                                               │
                  └───────────────────────┬───────────────────────┘
                                          ▼
                   ┌─────────────────────────────────────────────┐
                   │   Sliding Window RingBuffer (Default 60s)   │
                   └──────────────────────┬──────────────────────┘
                                          ▼
            ┌─────────────────────────────┴─────────────────────────────┐
            ▼                                                           ▼
  Stack & Framework Rules Engine                          Real Memory Forensics Engine
  (Event Loop / ORM / Lock / Stuck / CPU)                 (PSS/USS/CoW / Leak vs Duplicate)
            │                                                           │
            └─────────────────────────────┬─────────────────────────────┘
                                          ▼
            ┌─────────────────────────────┴─────────────────────────────┐
            ▼                                                           ▼
  Standalone Zero-CDN HTML Report                         Web Diagnostics & Replay Studio
  (Swimlane + Live Topology + Memory + Flamegraph)        (React + Express Local Server)
```

<details>
<summary><b>Repository Structure</b></summary>

```text
.
├── pyxray/                     # Python diagnostic engine & CLI
│   ├── cli.py                  # CLI entrypoint (list / env-check / record / watch)
│   ├── models.py               # Data models, SlidingWindowBuffer & string-interning encoder
│   ├── demo_presets.py         # 60s FastAPI & Django multi-process preset generator
│   ├── discovery/              # Service discovery & resource probes (systemd / supervisor / procfs / memory)
│   ├── sampler/                # Non-blocking sampler (py-spy parser, env-check, /proc fallback)
│   ├── analyzer/               # Framework-aware rules & PSS/USS/CoW memory forensics engine
│   ├── ui/                     # Live terminal watch dashboard (non-blocking 'e' HTML export)
│   └── report/                 # Zero-CDN standalone interactive HTML report generator
├── src/                        # Web Diagnostics & Replay Studio (React + TypeScript + Tailwind)
│   ├── components/             # Overview, Swimlane, Topology Graph, Stack Inspector, Memory, Flamegraph
│   ├── utils/                  # Replay decoder, topology layout engine & node:test unit suite
│   └── types/                  # Shared report payload TypeScript contracts
├── examples/                   # Fault-injection playgrounds (FastAPI event-loop block / Django ORM & locks)
├── docs/images/                # README logo assets & product screenshots
├── tests/                      # Python unittest suite
├── scripts/                    # Git engineering hook installer
├── server.ts                   # Local Express API server
├── CONTRIBUTING.md             # Conventional Commits & contributor workflow
├── CHANGELOG.md                # Release changelog
└── LICENSE                     # Apache License 2.0
```

</details>

---

## Testing & Contributing

Run the full automated verification suite before opening a pull request:

```bash
# 1. Python engine, service discovery, memory forensics & zero-CDN report tests
python3 -m unittest discover -s tests -v

# 2. TypeScript replay decoder & topology layout tests
npx --yes tsx --test src/utils/replayEngine.test.ts

# 3. Strict TypeScript check & production bundle build
npm run lint
npm run build
```

This repository enforces **Conventional Commits** and automated `commit-msg` validation. See [CONTRIBUTING.md](./CONTRIBUTING.md) and [CHANGELOG.md](./CHANGELOG.md), and install the local commit template and hooks with:

```bash
bash scripts/install-git-hooks.sh
```

---

## License

`pyxray` is open-source software licensed under the **[Apache License 2.0](./LICENSE)**.

You are free to use, modify, and distribute this software in personal and commercial production environments, provided you retain the original copyright notice and [LICENSE](./LICENSE) terms.
