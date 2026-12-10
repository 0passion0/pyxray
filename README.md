<div align="center">

# pyxray

**生产级 · 绝对无侵入 · 可时间轴回放的 Python 实时运行诊断与真实内存剖析平台**

[![License](https://img.shields.io/badge/License-Apache--2.0-22c55e.svg?style=flat-square)](./LICENSE)
[![Python](https://img.shields.io/badge/Python-%E2%89%A5%203.10-3776ab.svg?style=flat-square&logo=python&logoColor=white)](./pyproject.toml)
[![Sampling](https://img.shields.io/badge/Sampling-py--spy%20%2B%20%2Fproc-0ea5e9.svg?style=flat-square)](#%E7%94%9F%E4%BA%A7%E7%8E%AF%E5%A2%83%E6%9D%83%E9%99%90%E4%B8%8E%E5%AE%89%E5%85%A8%E6%9C%BA%E5%88%B6)
[![Report](https://img.shields.io/badge/Report-Zero--CDN%20Single%20HTML-f59e0b.svg?style=flat-square)](#%E7%95%8C%E9%9D%A2%E4%B8%8E%E5%8A%9F%E8%83%BD%E9%A2%84%E8%A7%88)
[![Frameworks](https://img.shields.io/badge/Frameworks-FastAPI%20%7C%20Django%20%7C%20Celery-10b981.svg?style=flat-square)](#%E7%9C%9F%E5%AE%9E%E7%94%9F%E4%BA%A7%E4%BD%BF%E7%94%A8%E6%83%85%E5%86%B5)

<p>
  <a href="#%E7%95%8C%E9%9D%A2%E4%B8%8E%E5%8A%9F%E8%83%BD%E9%A2%84%E8%A7%88">界面预览</a> ·
  <a href="#%E7%9C%9F%E5%AE%9E%E7%94%9F%E4%BA%A7%E4%BD%BF%E7%94%A8%E6%83%85%E5%86%B5">使用情况</a> ·
  <a href="#%E5%BF%AB%E9%80%9F%E5%BC%80%E5%A7%8B">快速开始</a> ·
  <a href="#cli-%E5%91%BD%E4%BB%A4%E9%80%9F%E6%9F%A5">CLI 速查</a> ·
  <a href="#%E7%B3%BB%E7%BB%9F%E6%9E%B6%E6%9E%84">系统架构</a> ·
  <a href="#%E5%BC%80%E6%BA%90%E5%8D%8F%E8%AE%AE">开源协议</a>
</p>

</div>

---

线上 Python 服务（尤其是多进程架构的 **Django / Gunicorn / uWSGI** 与 **FastAPI / Uvicorn / ASGI**）出现接口偶发卡顿、事件循环阻塞或内存持续攀升时，往往难以在线复现，更不敢使用会暂停进程的 `gdb` 或侵入式探针。

**`pyxray`** 基于外部无阻塞采样与 Linux 只读 `/proc` 采集，在**不中断、不重启、不修改一行业务代码**的前提下，实时记录最近 60 秒（可调）内的 `Master -> Worker -> Thread -> Call Stack` 执行轨迹与真实物理内存形态（PSS / USS / CoW），并一键导出**零 CDN、单文件可离线交互回放的 HTML 诊断报告**。

<div align="center">
  <img src="./docs/images/overview-swimlane.png" alt="pyxray 全局体检结论与 60s 多线程时间轴" width="96%" />
  <br />
  <sub>▲ <b>全局体检结论与 60s 并发时间轴</b> — 自动识别 FastAPI 事件循环同步阻塞、内存持续堆积、多进程 CoW 冗余与慢 SQL 热点</sub>
</div>

---

## 界面与功能预览

导出的单文件 HTML 报告与 Web 工作台均提供完全一致的暗色高对比交互视图，支持任意时刻回放与钻取定位：

<table>
  <tr>
    <td width="50%" valign="top">
      <div align="center">
        <img src="./docs/images/live-topology.png" alt="并发进程、线程与调用链实时拓扑图" />
      </div>
      <p><b>1. 并发进程 · 线程 · 调用链实时拓扑图</b><br />
      直观呈现 <code>Master → P1 ══ 并发执行 ══ P2</code> 进程协作结构、各节点 CPU% / 真实内存 PSS / FD / TCP 指标、带等待/阻塞自环 <code>↻</code> 的线程状态及通俗中文「现在在干嘛」解读。</p>
    </td>
    <td width="50%" valign="top">
      <div align="center">
        <img src="./docs/images/stack-inspector.png" alt="进程-线程-调用栈分栏快照排查器" />
      </div>
      <p><b>2. 进程 → 线程 → 调用栈分栏实时快照</b><br />
      按进程与线程筛选、关键字过滤（如 <code>requests</code> / <code>views.py</code> / <code>lock</code>），自动高亮业务代码与关键变化帧，并支持一键折叠/展开框架与底层标准库帧。</p>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <div align="center">
        <img src="./docs/images/memory-forensics.png" alt="真实物理内存 PSS/USS/CoW 剖析与 60s 轨迹" />
      </div>
      <p><b>3. 真实物理内存剖析与 60s 趋势识别</b><br />
      自动剥离多进程共享页重复计算，精准区分<b>真实物理内存（PSS）</b>、<b>独占私有（USS）</b>与虚高叠加的<b>表观 RSS</b>；通过 60 秒轨迹识别单向堆积与瞬时峰值。</p>
    </td>
    <td width="50%" valign="top">
      <div align="center">
        <img src="./docs/images/memory-consumers.png" alt="内存占用归因：重复定义 vs 内存堆积" />
      </div>
      <p><b>4. 是什么在占用内存？（归因与 CoW 诊断）</b><br />
      逐项定位「内存持续堆积」对应业务代码位置、「多 Worker 重复定义 / CoW 失效」体积、「Python 常驻堆 / Arena」、「原生 <code>.so</code> 扩展」与「线程栈 / FD / TCP 缓冲」。</p>
    </td>
  </tr>
  <tr>
    <td colspan="2" valign="top">
      <div align="center">
        <img src="./docs/images/flamegraph-hotspots.png" alt="60s 聚合调用栈火焰图与 Top 耗时函数" width="88%" />
      </div>
      <p align="center"><b>5. 60s 聚合调用栈火焰图与 Top 耗时热点排行</b> — 支持点击任意函数块缩放聚焦，并一键跳转至对应时刻的时间轴回放与调用栈详情。</p>
    </td>
  </tr>
</table>

---

## 真实生产使用情况

### 场景一：上线前 / 排障前 3 秒完成环境体检与服务自动发现

在多进程服务器上常常分不清 Gunicorn / Uvicorn 谁是 Master、哪些是 Worker。先运行环境检测与服务发现：

```bash
pyxray env-check
pyxray list
```

真实终端输出示例：

```text
=== pyxray 采样环境体检 ===
• py-spy 路径      : 未安装 (将支持 /proc 降级观测)
• 权限/能力        : root | CAP_SYS_PTRACE=已具备
• ptrace_scope     : 1
• psutil / rich    : psutil=/proc兜底 | rich=纯文本兜底

诊断提示与一键修复命令：
  1. [需处理] 未检测到外部无阻塞采样器 py-spy
     原因: pyxray 依赖 py-spy (--nonblocking --idle --subprocesses) 从目标进程内存安全读取 Python 调用栈，不会暂停或侵入线上业务。
     修复: pip install py-spy && py-spy --version
```

`pyxray list` 会自动扫描本机 `systemd`、`supervisor` 与独立 Python 进程，自动归并同一进程树并识别框架类型（`FastAPI` / `Django` / `Celery` / `Python`）、Master PID、Worker 数量与启动命令。

---

### 场景二：排查 FastAPI / Uvicorn 接口毛刺与事件循环同步阻塞

线上 FastAPI 接口 P99 突然飙升，怀疑异步协程中混入了同步 `requests`、阻塞数据库驱动或 `time.sleep`。直接按 **systemd 服务名** 无侵入采集 60 秒：

```bash
sudo pyxray record --systemd orders-fastapi.service --duration 60 --output reports/orders-fastapi.html
```

**诊断效果**：
- 自动通过 `systemctl show` 与 `cgroup` 拉出 `[Master] PID 20410 -> [Worker] 20411 / 20412` 完整进程树。
- 诊断引擎自动告警：**Worker #20411 的 MainThread 有 58.3% 的时间在事件循环内同步阻塞于 `app/api/orders.py:87 in sync_block_erp_lookup()` → `requests.sessions.send()`**，导致同 Worker 下所有并发异步请求被整体卡死。
- 打开生成的单文件 `reports/orders-fastapi.html`，拖动时间轴即可回放每次阻塞发生瞬间各并发 Worker 的调用链与线程状态。

---

### 场景三：排查 Django / Gunicorn 慢 ORM、锁竞争与服务器真实内存虚高

发现监控显示容器 RSS 告警或偶发请求锁等待，按 **Supervisor 进程组** 采样：

```bash
sudo pyxray record --supervisor "ecommerce_django:*" --duration 60 --output reports/django.html
```

**诊断效果**：
- 自动区分 **WSGI 中间件 / 视图 / Django ORM / DRF 序列化 / 锁等待 (`threading.Lock.acquire`)**。
- **真实内存防误判**：在「真实内存与占用诊断」中清晰给出服务 **真实物理内存 PSS = 292.6 MB**（而非容易误报的累加 RSS = 353.7 MB，已自动扣除操作系统 61.1 MB Copy-on-Write 共享页）。
- **明确区分泄漏 vs 重复定义**：同时抓出 `order_serializer.py` 引发的 **+25.0 MB/60s 单向内存堆积**，以及多 Worker 未启用 `--preload` 导致的 **39.3 MB 路由/Schema 重复私有副本**。

---

### 场景四：终端 `watch` 实时盯盘，发现异常瞬间按 `e` 零卡顿导出

压测或等待复现偶发慢请求时，开启最近 60 秒内存环形缓冲区实时观测：

```bash
sudo pyxray watch --systemd orders-fastapi.service --window 60 --interval 0.5
```

- 终端实时刷新展示 `进程树 → 活跃线程 → 当前执行位置 → PSS/CPU`；
- 问题一旦出现，按下键盘 **`e`**，后台独立线程立即冻结当前 60 秒环形缓冲区并导出字典压缩后的单文件 `.html` 报告，**不卡顿前台采样，不中断业务流量**。

---

## 核心能力对比

| 维度 | `pyxray` 无侵入方案 | 传统侵入式 APM / `gdb` |
| :--- | :--- | :--- |
| **业务侵入性** | **零修改、零注入、零重启**，随时接管随时退出 | 需引入 SDK、改代码或重启进程 |
| **生产安全性** | 强制 `py-spy --nonblocking` + 只读 `/proc`，**绝不暂停进程** | `gdb` 会冻结进程，误用易引发线上超时雪崩 |
| **多进程定位** | 原生 `--systemd` / `--supervisor` 自动还原 `Master → Worker` 树 | 需手动 `ps` 翻找多个 Worker PID 逐个挂载 |
| **内存真实性** | 解析 `/proc/<pid>/smaps` 还原 **PSS / USS / CoW 共享率**，归因泄漏与重复定义 | 仅看 RSS 易多倍虚高，难区分泄漏还是 CoW 失效 |
| **离线报告交付** | **单文件零 CDN HTML**（字典去重压缩 > 98%），支持时间轴回放与拓扑图 | 依赖线上控制台或笨重的多文件静态资源 |

---

## 快速开始

### 1. 安装 Python CLI（推荐生产环境）

要求 Python `>= 3.10`（在 Linux 生产环境安装 `py-spy` 与 `psutil` 可解锁全量调用栈与跨平台网络采集能力）：

```bash
# 克隆仓库并安装 pyxray CLI
git clone <your-repo-url> && cd pyxray
pip install -e .

# 安装外部无阻塞采样器与增强采集依赖
pip install py-spy psutil rich typer
```

### 2. 启动 Web 诊断与回放工作台 + 内置故障靶场

工作台要求 Node.js `>= 20`，支持直接加载离线报告或一键拉起内置的 FastAPI / Django 故障靶场进行实时采样演练：

```bash
npm install
python3 -m pyxray.demo_presets   # 生成 FastAPI 与 Django 60s 演示报告
npm run dev                      # 访问工作台 http://localhost:3000
```

> 进入 Web 工作台的 **「服务发现与采样」** 页面，即可在不影响宿主服务的情况下一键启动 `examples/target_fastapi.py` 或 `examples/target_django_style.py` 靶场进程，体验真实采样、阻塞识别与单文件导出。

---

## CLI 命令速查

| 子命令 | 用途 | 常用参数示例 |
| :--- | :--- | :--- |
| `pyxray list` | 自动扫描本机 Python / Django / FastAPI 服务 | `pyxray list` |
| `pyxray env-check` | 检查 `py-spy`、`CAP_SYS_PTRACE`、内核 `ptrace_scope` | `pyxray env-check` |
| `pyxray watch` | 维护最近 `N` 秒环形缓冲区实时观测，按 `e` 导出 | `sudo pyxray watch --systemd api.service --window 60 --interval 0.5` |
| `pyxray record` | 定向无侵入录制指定时长并生成 HTML 报告 | `sudo pyxray record --supervisor "worker:*" --duration 60 -o report.html` |

<details>
<summary><b>展开查看目标定位兜底方式与输出参数说明</b></summary>

- `--systemd <service_name>`：通过 `systemctl show` 与 cgroup 递归拉取完整服务进程树（推荐）
- `--supervisor <program_name>`：通过 `supervisorctl` 定位单进程或 `group:*` 进程组（推荐）
- `--pid <pid>`：指定 Master 或任意目标 PID（自动递归纳入其所有子 Worker）
- `--match <keyword>`：按启动命令行关键字匹配目标服务（自动排除 `pyxray` / `py-spy` 自身）
- `--window <sec>` / `--duration <sec>`：滑动时间窗或定向录制秒数（默认 `60`）
- `--interval <sec>`：采样周期（默认 `0.5`，即 2Hz）
- `--output <path>` / `-o <path>`：输出单文件 HTML 报告路径；可附加 `--json <path>` 同步输出结构化 JSON

</details>

---

## 生产环境权限与安全机制

Linux 内核默认限制非同源进程读取其他进程内存页，外部无阻塞采样通常需以下任一权限配置：

```bash
# 方式 1：临时使用 sudo 运行（最直接）
sudo pyxray record --systemd myapi.service --duration 60 -o reports/myapi.html

# 方式 2：仅为 py-spy 授予只读 ptrace 能力，无需全程 root 权限
sudo setcap cap_sys_ptrace=ep "$(which py-spy)"

# 方式 3：Docker / Kubernetes 容器排障时附加 SYS_PTRACE
docker run --cap-add=SYS_PTRACE ...
```

当检测到环境缺少 `py-spy` 或未具备 `CAP_SYS_PTRACE` 时，`pyxray` 不会异常崩溃，而是明确给出中文原因与上述修复命令，并支持降级为只读 `/proc` 进程/线程/内存状态观测。

---

## 系统架构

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
<summary><b>展开查看项目目录结构</b></summary>

```text
.
├── pyxray/                     # Python 核心诊断引擎与 CLI
│   ├── cli.py                  # CLI 入口（list / env-check / record / watch）
│   ├── models.py               # 采样数据模型、SlidingWindowBuffer 与字典压缩编码器
│   ├── demo_presets.py         # 60s FastAPI / Django 真实场景演示报告生成器
│   ├── discovery/              # 服务发现与资源采集（systemd / supervisor / procfs / memory）
│   ├── sampler/                # 无阻塞采样器（py-spy 封装解析、环境自检、/proc 降级）
│   ├── analyzer/               # 智能诊断引擎（框架栈帧分类、阻塞/锁/热点与内存归因）
│   ├── ui/                     # 终端 watch 看板（支持快捷键 e 后台零卡顿导出）
│   └── report/                 # 零 CDN 单文件 HTML 报告生成器与内嵌交互模板
├── src/                        # Web 诊断与回放工作台（React + TypeScript + Tailwind）
│   ├── components/             # 全局概览、泳道回放、并发拓扑图、调用栈分栏、内存剖析、火焰图
│   ├── utils/                  # 前端回放引擎、拓扑布局与 node:test 单元测试
│   └── types/                  # 前后端统一报告数据结构
├── examples/                   # 可运行故障靶场（FastAPI 事件循环阻塞 / Django ORM 与锁竞争）
├── docs/images/                # README 界面与功能预览高清截图
├── tests/                      # Python 单元测试套件
├── scripts/                    # Git 提交模板与 commit-msg hook 安装脚本
├── server.ts                   # 本地全栈 Express API 服务
├── CONTRIBUTING.md             # Git 提交规范与贡献指南
├── CHANGELOG.md                # 版本变更记录
└── LICENSE                     # Apache License 2.0 开源协议
```

</details>

---

## 测试校验与工程规范

提交代码或发版前请运行全套自动化测试与静态检查：

```bash
# 1. Python 诊断引擎、服务发现、内存剖析与零 CDN 报告测试
python3 -m unittest discover -s tests -v

# 2. TypeScript 回放引擎与拓扑布局单元测试
npx --yes tsx --test src/utils/replayEngine.test.ts

# 3. 严格类型检查与生产构建
npm run lint
npm run build
```

本项目遵循 **Conventional Commits** 提交规范与分支协作约定，详情请参阅 [CONTRIBUTING.md](./CONTRIBUTING.md) 与 [CHANGELOG.md](./CHANGELOG.md)。首次参与开发可执行以下脚本启用本地提交模板与格式校验钩子：

```bash
bash scripts/install-git-hooks.sh
```

---

## 开源协议

本项目基于 **[Apache License 2.0](./LICENSE)** 开源协议发布：

- 允许个人与企业免费使用、修改、分发及用于商业生产环境；
- 分发或衍生作品需保留原始版权声明与 [LICENSE](./LICENSE) 协议文本，并在显著修改的文件中标注变更说明。
